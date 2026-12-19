package edu.rvce.pace.job;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.rvce.pace.common.Event;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.TreeMap;
import org.apache.flink.runtime.testutils.MiniClusterResourceConfiguration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.test.junit5.MiniClusterExtension;
import org.apache.flink.util.CloseableIterator;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.RegisterExtension;
import org.junit.jupiter.api.io.TempDir;

/** T09 measurement harness: timing samples, synthetic work and pacing leave results unchanged. */
class MeasureTest {
  private static final int P = 4;
  private static final long WINDOW = 1000;
  private static final int N = 20_000;

  @RegisterExtension
  static final MiniClusterExtension CLUSTER =
      new MiniClusterExtension(
          new MiniClusterResourceConfiguration.Builder()
              .setNumberTaskManagers(1)
              .setNumberSlotsPerTaskManager(8)
              .build());

  static List<String> lines() {
    Random r = new Random(7);
    List<String> out = new ArrayList<>();
    for (int i = 0; i < N; i++) {
      int k = r.nextDouble() < 0.3 ? 0 : r.nextInt(300);
      double work = k == 0 ? 2.0 : 0.5 + (k % 3);
      out.add(i + "\t" + i / 5 + "\tk" + k + "\t" + work + "\t" + (1 + r.nextInt(100)) + "\t0\t0");
    }
    return out;
  }

  static List<String> run(String policy, DataStream<Event> src, Stages.Measure m, int sources)
      throws Exception {
    PaceJob.Config c =
        new PaceJob.Config(policy, P, sources, WINDOW, 0, Map.of(), Map.of(), Map.of(), m);
    List<String> out = new ArrayList<>();
    try (CloseableIterator<String> it =
        PaceJob.buildEvents(src.getExecutionEnvironment(), src, c).executeAndCollect()) {
      it.forEachRemaining(out::add);
    }
    return out;
  }

  static TreeMap<String, String> exact(List<String> out) {
    TreeMap<String, String> m = new TreeMap<>();
    for (String s : out) {
      String[] t = s.split("\t");
      if (t[0].equals("R")) {
        m.put(t[1] + "@" + t[2], t[3] + "/" + t[4] + "/" + t[5]);
      }
    }
    return m;
  }

  @Test
  void samplesAreTheDeterministicOneInNAfterWarmupAndResultsAreUnchanged() throws Exception {
    List<Event> events = lines().stream().map(Event::parseTsv).toList();
    StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
    TreeMap<String, String> plain =
        exact(run("shuffle", env.fromData(events).setParallelism(1), Stages.Measure.OFF, 2));
    Stages.Measure m = new Stages.Measure(200, 5_000, 64);
    List<String> out = run("shuffle", env.fromData(events).setParallelism(1), m, 2);
    assertEquals(plain, exact(out));
    List<Long> ids = new ArrayList<>();
    for (String s : out) {
      String[] t = s.split("\t");
      if (t[0].equals("S")) {
        ids.add(Long.parseLong(t[2]));
        assertTrue(Long.parseLong(t[5]) > 0, "service time");
        assertEquals(-1, Long.parseLong(t[6]), "no ingest stamp → no latency");
      }
    }
    long want = 0;
    for (long i = 5_000; i < N; i++) {
      want += i % 64 == 0 ? 1 : 0;
    }
    assertEquals(want, ids.size());
    assertTrue(ids.stream().allMatch(i -> i >= 5_000 && i % 64 == 0));
  }

  @Test
  void pacedSourceHoldsItsRateAndStampsScheduledTimes(@TempDir Path dir) throws Exception {
    Path trace = dir.resolve("t.tsv");
    Files.write(trace, lines().subList(0, 4_000));
    Path stats = dir.resolve("src");
    StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
    @SuppressWarnings("deprecation")
    DataStream<Event> src =
        env.addSource(new PacedSource(trace.toString(), 20_000, stats.toString()))
            .setParallelism(1);
    List<String> out = run("hash", src, new Stages.Measure(0, 0, 1), 2);
    String[] st = Files.readString(stats).strip().split("\t");
    double seconds = (Long.parseLong(st[2]) - Long.parseLong(st[0])) / 1e9;
    assertEquals(4_000, Long.parseLong(st[4]));
    assertTrue(seconds >= 3_999 / 20_000.0, "not faster than the schedule: " + seconds);
    long latencies = out.stream().filter(s -> s.startsWith("S\t")).count();
    assertEquals(4_000, latencies);
    assertTrue(
        out.stream()
            .filter(s -> s.startsWith("S\t"))
            .allMatch(s -> Long.parseLong(s.split("\t")[6]) > 0));
  }

  @Test
  void burnIsDeterministic() {
    assertEquals(Stages.burn(3, 1000), Stages.burn(3, 1000));
    assertTrue(Stages.burn(3, 1000) != Stages.burn(3, 999));
  }
}
