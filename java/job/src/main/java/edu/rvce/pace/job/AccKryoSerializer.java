package edu.rvce.pace.job;

import com.esotericsoftware.kryo.Kryo;
import com.esotericsoftware.kryo.Serializer;
import com.esotericsoftware.kryo.io.Input;
import com.esotericsoftware.kryo.io.Output;
import edu.rvce.pace.aggregates.Acc;
import java.io.Serializable;

/** Kryo serializer for Acc (state snapshots), via Acc's byte encoding. */
public class AccKryoSerializer extends Serializer<Acc> implements Serializable {
  @Override
  public void write(Kryo kryo, Output out, Acc acc) {
    byte[] b = acc.toBytes();
    out.writeInt(b.length);
    out.writeBytes(b);
  }

  @Override
  public Acc read(Kryo kryo, Input in, Class<Acc> type) {
    return Acc.fromBytes(in.readBytes(in.readInt()));
  }
}
