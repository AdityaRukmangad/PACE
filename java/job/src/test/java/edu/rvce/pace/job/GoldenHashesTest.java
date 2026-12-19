package edu.rvce.pace.job;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import org.apache.flink.runtime.state.KeyGroupRangeAssignment;
import org.apache.flink.shaded.guava31.com.google.common.hash.Hashing;
import org.junit.jupiter.api.Test;

/**
 * Golden values from the real Flink and Guava code, shared with the Python simulator
 * (sim/hashing.py, tests/python/test_sim_hashing.py). Regenerate with {@code mvn -pl job test
 * -Dtest=GoldenHashesTest -Dgolden.write=true}; otherwise the test checks the committed files.
 */
class GoldenHashesTest {
  private static final Path GOLDEN = Path.of("..", "..", "tests", "golden");
  private static final int[] PARALLELISM = {1, 4, 8, 16, 32, 64, 128, 512};
  private static final int[] PKG_SEEDS = {13, 17, 19, 23};

  static List<String> keys() {
    List<String> k = new ArrayList<>();
    for (int i = 0; i <= 300; i++) {
      k.add(Integer.toString(i));
    }
    k.addAll(
        List.of(
            "",
            "enwiki",
            "wikidatawiki",
            "commonswiki",
            "enwiki:Main Page",
            "132-138",
            "161@08",
            "flink",
            "日本語",
            "café",
            "🙂emoji",
            "0123456789abcdef0123456789abcdef/3kabc",
            "a-very-long-key-that-spans-more-than-sixteen-bytes-for-murmur-blocks"));
    return k;
  }

  @Test
  void flinkKeyGroups() throws IOException {
    List<String> rows = new ArrayList<>();
    rows.add("key\tmax_parallelism\tparallelism\tkey_group\toperator_index");
    for (String key : keys()) {
      for (int p : PARALLELISM) {
        int mp = KeyGroupRangeAssignment.computeDefaultMaxParallelism(p);
        int kg = KeyGroupRangeAssignment.assignToKeyGroup(key, mp);
        int op = KeyGroupRangeAssignment.assignKeyToParallelOperator(key, mp, p);
        assertTrue(op >= 0 && op < p);
        rows.add(String.join("\t", escape(key), "" + mp, "" + p, "" + kg, "" + op));
      }
    }
    writeOrCompare("flink_keygroup.tsv", rows);
  }

  @Test
  void guavaMurmur3For128() throws IOException {
    List<String> rows = new ArrayList<>();
    rows.add("key\tseed\tas_long");
    for (String key : keys()) {
      for (int seed : PKG_SEEDS) {
        long v = Hashing.murmur3_128(seed).hashBytes(key.getBytes(StandardCharsets.UTF_8)).asLong();
        rows.add(String.join("\t", escape(key), "" + seed, "" + v));
      }
    }
    writeOrCompare("guava_murmur3_128.tsv", rows);
  }

  private static String escape(String s) {
    return s.isEmpty() ? "<empty>" : s;
  }

  private static void writeOrCompare(String name, List<String> rows) throws IOException {
    Path file = GOLDEN.resolve(name);
    if (Boolean.getBoolean("golden.write")) {
      Files.createDirectories(GOLDEN);
      Files.write(file, rows, StandardCharsets.UTF_8);
      return;
    }
    assertTrue(
        Files.exists(file), "missing golden file " + file + "; run with -Dgolden.write=true");
    assertEquals(rows, Files.readAllLines(file, StandardCharsets.UTF_8), name + " drifted");
  }
}
