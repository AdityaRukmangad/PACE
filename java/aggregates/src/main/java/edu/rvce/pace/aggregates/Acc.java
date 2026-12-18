package edu.rvce.pace.aggregates;

import com.tdunning.math.stats.MergingDigest;
import com.tdunning.math.stats.TDigest;
import java.nio.ByteBuffer;
import org.apache.datasketches.hll.HllSketch;
import org.apache.datasketches.hll.TgtHllType;
import org.apache.datasketches.hll.Union;

/**
 * Mergeable window accumulator used by both stages: count and sum (exact), distinct count of f3
 * (HLL, lgK 12, mergeable exactly by register union), and the f1 value distribution (t-digest,
 * mergeable only approximately; its quantile error is reported instead of equality, Prop 4).
 *
 * <p>Sum is exact when the summed values are integers below 2^53 (W1 cents, W4 f1 = 1..100), so
 * single-stage and two-stage results can be compared with equality.
 */
public final class Acc {
  public static final int LG_K = 12;
  public static final double COMPRESSION = 100;

  private long count;
  private double sum;
  private HllSketch hll;
  private TDigest digest;

  public Acc() {
    hll = new HllSketch(LG_K, TgtHllType.HLL_8);
    digest = new MergingDigest(COMPRESSION);
  }

  public void add(double value, long distinctItem) {
    count++;
    sum += value;
    hll.update(distinctItem);
    digest.add(value);
  }

  /** Merges {@code o} into this accumulator; {@code o} is not changed. */
  public Acc merge(Acc o) {
    count += o.count;
    sum += o.sum;
    Union u = new Union(LG_K);
    u.update(hll);
    u.update(o.hll);
    hll = u.getResult(TgtHllType.HLL_8);
    digest.add(o.digest);
    return this;
  }

  public long count() {
    return count;
  }

  public double sum() {
    return sum;
  }

  public double distinct() {
    // composite estimator: a function of the registers only, so a merged sketch and the sketch
    // of the whole stream report the same value (getEstimate() would use HIP for an unmerged
    // sketch and the composite estimator for a union result)
    return hll.getCompositeEstimate();
  }

  public double quantile(double q) {
    return count == 0 ? Double.NaN : digest.quantile(q);
  }

  public byte[] toBytes() {
    byte[] h = hll.toCompactByteArray();
    ByteBuffer d = ByteBuffer.allocate(digest.byteSize());
    digest.asBytes(d);
    byte[] db = d.array();
    ByteBuffer b = ByteBuffer.allocate(8 + 8 + 4 + h.length + 4 + db.length);
    b.putLong(count).putDouble(sum).putInt(h.length).put(h).putInt(db.length).put(db);
    return b.array();
  }

  public static Acc fromBytes(byte[] bytes) {
    ByteBuffer b = ByteBuffer.wrap(bytes);
    Acc a = new Acc();
    a.count = b.getLong();
    a.sum = b.getDouble();
    byte[] h = new byte[b.getInt()];
    b.get(h);
    a.hll = HllSketch.heapify(h);
    byte[] d = new byte[b.getInt()];
    b.get(d);
    a.digest = MergingDigest.fromBytes(ByteBuffer.wrap(d));
    return a;
  }
}
