package edu.rvce.pace.job;

import java.io.BufferedWriter;
import java.io.IOException;
import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.util.CloseableIterator;

/**
 * Measurement harness (T09) on the embedded MiniCluster, i.e. local execution in one JVM, not a
 * distributed deployment. Same pipeline as {@link PaceJob} with a {@link PacedSource} and a
 * measured partial stage ({@link Stages.Measure}).
 *
 * <p>Usage: Bench trace.tsv out.tsv policy P S windowMs rate unitIters warmupId sampleEvery
 * [plan.tsv epochs.tsv cost.tsv]. rate in records/s (≤ 0: as fast as possible).
 *
 * <p>out.tsv keeps every line but the per-(key, window) results: "C" subtask counts and "S" timing
 * samples (see {@link Stages#SAMPLES}), "M\tnanoTime\tcpuTicks\trssKb" process samples every 250
 * ms, "G\tcollections\tgcMs", "SRC\t..." source stats ({@link PacedSource}) and "X\tresults\t
 * recordsCounted\tdigest\twallNs". The digest is an order-independent 64-bit sum of FNV-1a hashes
 * over (key, windowEnd, count, sum, distinct) of every result, so runs of different policies can be
 * checked for identical exact aggregates without storing them.
 */
public final class Bench {
  private Bench() {}

  /**
   * Network-buffer flush timeout for every run (Flink's default is 100 ms, which would dominate
   * per-event latency: a record waits in a partly filled output buffer until the flush). Same for
   * every policy and mode.
   */
  static final long BUFFER_TIMEOUT_MS = 1;

  static long fnv1a(String s) {
    long h = 0xcbf29ce484222325L;
    for (byte b : s.getBytes(StandardCharsets.UTF_8)) {
      h = (h ^ (b & 0xff)) * 0x100000001b3L;
    }
    return h;
  }

  /** utime + stime of this process in clock ticks, and its resident set in kB (Linux /proc). */
  static long[] procSample() {
    try {
      String stat = Files.readString(Path.of("/proc/self/stat"));
      String[] f = stat.substring(stat.lastIndexOf(')') + 2).split(" ");
      long ticks = Long.parseLong(f[11]) + Long.parseLong(f[12]); // fields 14, 15
      long rss = -1;
      for (String l : Files.readAllLines(Path.of("/proc/self/status"))) {
        if (l.startsWith("VmRSS:")) {
          rss = Long.parseLong(l.replaceAll("\\D", ""));
        }
      }
      return new long[] {ticks, rss};
    } catch (IOException | RuntimeException e) {
      return new long[] {-1, -1};
    }
  }

  @SuppressWarnings("deprecation")
  public static void main(String[] args) throws Exception {
    Path trace = Path.of(args[0]);
    Path out = Path.of(args[1]);
    String policy = args[2];
    int p = Integer.parseInt(args[3]);
    int s = Integer.parseInt(args[4]);
    long windowMs = Long.parseLong(args[5]);
    double rate = Double.parseDouble(args[6]);
    Stages.Measure m =
        new Stages.Measure(
            Long.parseLong(args[7]), Long.parseLong(args[8]), Integer.parseInt(args[9]));
    PaceJob.Config c =
        new PaceJob.Config(
            policy,
            p,
            s,
            windowMs,
            0L,
            args.length > 10 ? PaceJob.readPlan(Path.of(args[10])) : Map.of(),
            args.length > 11 ? PaceJob.readPairs(Path.of(args[11]), Long::parseLong) : Map.of(),
            args.length > 12 ? PaceJob.readPairs(Path.of(args[12]), k -> k) : Map.of(),
            m);
    Path srcStats = Path.of(out + ".src");
    Configuration conf = new Configuration();
    conf.setString("taskmanager.memory.process.size", "3g");
    StreamExecutionEnvironment env =
        StreamExecutionEnvironment.createLocalEnvironment(Math.max(p, s), conf);
    env.setBufferTimeout(BUFFER_TIMEOUT_MS);
    var source =
        env.addSource(new PacedSource(trace.toString(), rate, srcStats.toString()), "paced")
            .setParallelism(1);

    try (BufferedWriter w = Files.newBufferedWriter(out)) {
      Thread sampler =
          new Thread(
              () -> {
                try {
                  while (!Thread.currentThread().isInterrupted()) {
                    long[] x = procSample();
                    synchronized (w) {
                      w.write("M\t" + System.nanoTime() + "\t" + x[0] + "\t" + x[1] + "\n");
                    }
                    Thread.sleep(250);
                  }
                } catch (InterruptedException | IOException e) {
                  Thread.currentThread().interrupt();
                }
              },
              "bench-proc-sampler");
      sampler.setDaemon(true);
      long results = 0;
      long counted = 0;
      long digest = 0;
      long t0 = System.nanoTime();
      sampler.start();
      try (CloseableIterator<String> it =
          PaceJob.buildEvents(env, source, c).executeAndCollect("bench-" + policy)) {
        while (it.hasNext()) {
          String line = it.next();
          if (line.startsWith("R\t")) {
            String[] t = line.split("\t");
            digest += fnv1a(t[1] + "\t" + t[2] + "\t" + t[3] + "\t" + t[4] + "\t" + t[5]);
            counted += Long.parseLong(t[3]);
            results++;
          } else {
            synchronized (w) {
              w.write(line);
              w.newLine();
            }
          }
        }
      }
      long wall = System.nanoTime() - t0;
      sampler.interrupt();
      sampler.join();
      long gcN = 0;
      long gcMs = 0;
      for (GarbageCollectorMXBean g : ManagementFactory.getGarbageCollectorMXBeans()) {
        gcN += Math.max(0, g.getCollectionCount());
        gcMs += Math.max(0, g.getCollectionTime());
      }
      w.write("G\t" + gcN + "\t" + gcMs + "\n");
      w.write("SRC\t" + Files.readString(srcStats).strip() + "\n");
      w.write(
          "X\t" + results + "\t" + counted + "\t" + Long.toUnsignedString(digest) + "\t" + wall);
      w.newLine();
    }
    Files.deleteIfExists(srcStats);
    System.out.printf("done %s P=%d rate=%.0f%n", policy, p, rate);
  }
}
