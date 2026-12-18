package edu.rvce.pace.job;

/** A partial accumulator of one (key, window) from one partial-stage subtask. */
public class Partial {
  public String key;
  public long windowEnd;
  public byte[] acc;

  public Partial() {}

  public Partial(String key, long windowEnd, byte[] acc) {
    this.key = key;
    this.windowEnd = windowEnd;
    this.acc = acc;
  }
}
