package edu.rvce.pace.aggregates;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.Random;
import org.junit.jupiter.api.Test;

class AccTest {
  @Test
  void mergeOfPartsEqualsWholeForCountSumHll() {
    Random r = new Random(7);
    Acc whole = new Acc();
    Acc[] parts = {new Acc(), new Acc(), new Acc()};
    for (int i = 0; i < 50_000; i++) {
      double v = 1 + r.nextInt(100);
      long d = r.nextInt(20_000);
      whole.add(v, d);
      parts[r.nextInt(3)].add(v, d);
    }
    Acc m = new Acc().merge(parts[0]).merge(parts[1]).merge(parts[2]);
    assertEquals(whole.count(), m.count());
    assertEquals(whole.sum(), m.sum(), 0.0);
    assertEquals(whole.distinct(), m.distinct(), 0.0);
    assertEquals(whole.quantile(0.5), m.quantile(0.5), 2.0);
    assertEquals(whole.quantile(0.99), m.quantile(0.99), 2.0);
  }

  @Test
  void bytesRoundTrip() {
    Acc a = new Acc();
    for (int i = 0; i < 1000; i++) {
      a.add(i % 37, i);
    }
    Acc b = Acc.fromBytes(a.toBytes());
    assertEquals(a.count(), b.count());
    assertEquals(a.sum(), b.sum(), 0.0);
    assertEquals(a.distinct(), b.distinct(), 0.0);
    assertEquals(a.quantile(0.9), b.quantile(0.9), 1e-9);
  }
}
