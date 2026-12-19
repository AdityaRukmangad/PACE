package edu.rvce.pace.common;

/**
 * One trace record (common schema, ingest/trace_schema.py): id, event time (UTC ms), key, numeric
 * fields f0..f3. Public fields and a no-arg constructor make it a Flink POJO.
 */
public class Event {
  public long id;
  public long eventTime;
  public String key;
  public double f0;
  public double f1;
  public double f2;
  public double f3;

  /**
   * Measurement harness only (T09): the monotonic time (System.nanoTime) the record was scheduled
   * for ingestion by the paced source. 0 elsewhere; not part of the trace.
   */
  public long ingestNs;

  public Event() {}

  public Event(long id, long eventTime, String key, double f0, double f1, double f2, double f3) {
    this.id = id;
    this.eventTime = eventTime;
    this.key = key;
    this.f0 = f0;
    this.f1 = f1;
    this.f2 = f2;
    this.f3 = f3;
  }

  /** Parses a line of the TSV export (ingest/export_tsv.py): id, eventTime, key, f0..f3. */
  public static Event parseTsv(String line) {
    String[] t = line.split("\t", -1);
    return new Event(
        Long.parseLong(t[0]),
        Long.parseLong(t[1]),
        t[2],
        Double.parseDouble(t[3]),
        Double.parseDouble(t[4]),
        Double.parseDouble(t[5]),
        Double.parseDouble(t[6]));
  }
}
