package edu.rvce.pace.job;

import edu.rvce.pace.common.Event;
import java.io.BufferedReader;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.locks.LockSupport;
import org.apache.flink.streaming.api.functions.source.SourceFunction;

/**
 * Measurement harness source (T09): replays a TSV trace at a fixed rate, in trace order, on one
 * subtask. The whole trace is parsed before the clock starts, so parsing is outside the measured
 * interval. Record i is scheduled at start + i / rate and stamped with that scheduled time ({@link
 * Event#ingestNs}), not the time it actually left: when the job falls behind, the delay counts in
 * the latency (no coordinated omission). With rate ≤ 0 records leave as fast as the job accepts
 * them and carry their actual emission time. On finish it writes "scheduledNs\tfirstNs\tlastNs
 * \tmaxLagNs\trecords" to {@code statsFile} (lag = actual minus scheduled emission time).
 */
@SuppressWarnings("deprecation")
public class PacedSource implements SourceFunction<Event> {
  private final String trace;
  private final double rate;
  private final String statsFile;
  private volatile boolean running = true;

  public PacedSource(String trace, double rate, String statsFile) {
    this.trace = trace;
    this.rate = rate;
    this.statsFile = statsFile;
  }

  static List<Event> load(Path file) throws IOException {
    List<Event> out = new ArrayList<>();
    try (BufferedReader r = Files.newBufferedReader(file)) {
      for (String line = r.readLine(); line != null; line = r.readLine()) {
        if (!line.isBlank()) {
          out.add(Event.parseTsv(line));
        }
      }
    }
    return out;
  }

  /** Waits until System.nanoTime() ≥ t: parks while far away, spins for the last 100 µs. */
  static void waitUntil(long t) {
    for (long gap = t - System.nanoTime(); gap > 0; gap = t - System.nanoTime()) {
      if (gap > 100_000) {
        LockSupport.parkNanos(gap - 50_000);
      } else {
        Thread.onSpinWait();
      }
    }
  }

  @Override
  public void run(SourceContext<Event> ctx) throws Exception {
    List<Event> events = load(Path.of(trace));
    double periodNs = rate > 0 ? 1e9 / rate : 0;
    long start = System.nanoTime() + 1_000_000;
    long first = 0;
    long last = 0;
    long maxLag = 0;
    long n = 0;
    for (Event e : events) {
      if (!running) {
        break;
      }
      long sched = start + (long) (n * periodNs);
      if (rate > 0) {
        waitUntil(sched);
      }
      long now = System.nanoTime();
      e.ingestNs = rate > 0 ? sched : now;
      maxLag = Math.max(maxLag, now - sched);
      synchronized (ctx.getCheckpointLock()) {
        ctx.collect(e);
      }
      if (n == 0) {
        first = now;
      }
      last = now;
      n++;
    }
    Files.writeString(
        Path.of(statsFile),
        start + "\t" + first + "\t" + last + "\t" + (rate > 0 ? maxLag : -1) + "\t" + n + "\n");
  }

  @Override
  public void cancel() {
    running = false;
  }
}
