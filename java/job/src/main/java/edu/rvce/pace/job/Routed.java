package edu.rvce.pace.job;

/** A record after RouteAssigner: the routing decision is written into the record (rule 3). */
public class Routed {
  public int token; // keyBy key; WorkerTokens maps it to exactly one partial-stage subtask
  public int target;
  public String key;
  public long eventTime;
  public double value;
  public long distinct;
  public long id; // trace record id (deterministic 1-in-64 timing sample)
  public double work; // synthetic work units (trace column f0), used only when measuring
  public long ingestNs; // scheduled ingestion time (System.nanoTime), 0 if not measuring

  public Routed() {}
}
