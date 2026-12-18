package edu.rvce.pace.job;

import org.apache.flink.runtime.state.KeyGroupRangeAssignment;

/**
 * Integer keys that Flink's key-group assignment sends to each operator index: token[w] is the
 * smallest non-negative int routed to subtask w at parallelism p and the default max parallelism.
 * keyBy(token) therefore delivers a record to exactly the subtask the policy chose.
 */
public final class WorkerTokens {
  private WorkerTokens() {}

  public static int maxParallelism(int p) {
    return KeyGroupRangeAssignment.computeDefaultMaxParallelism(p);
  }

  public static int[] tokens(int p) {
    int maxPar = maxParallelism(p);
    int[] tok = new int[p];
    java.util.Arrays.fill(tok, -1);
    int found = 0;
    for (int n = 0; found < p; n++) {
      int w = KeyGroupRangeAssignment.assignKeyToParallelOperator(n, maxPar, p);
      if (tok[w] < 0) {
        tok[w] = n;
        found++;
      }
    }
    return tok;
  }

  /** Subtask that keyBy(key) sends a String key to (what B1 single-stage does). */
  public static int hashWorker(String key, int p) {
    return KeyGroupRangeAssignment.assignKeyToParallelOperator(key, maxParallelism(p), p);
  }
}
