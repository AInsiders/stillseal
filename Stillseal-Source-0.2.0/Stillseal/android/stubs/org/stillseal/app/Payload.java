package org.stillseal.app;

import android.content.Context;
import java.io.DataInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;

/** Compiler view of the recovered Payload class. Excluded from the rebuilt DEX. */
final class Payload {
  String root;
  int version;
  String kind;
  boolean packed;
  File zip;
  long zipSize;
  long total;
  ArrayList<Row> rows = new ArrayList<>();
  static final OutputStream DISCARD = null;
  static final byte[] ZERO = new byte[512];
  static final int LIMIT = 0x800000;

  static Payload parse(byte[] json) { return new Payload(); }
  static Payload read(InputStream in, long size, Receiver to, AtomicBoolean cancel, Context c)
      throws IOException { return null; }

  static final class Row {
    String path;
    boolean dir;
    long n;
    FilesAPI.Doc source;
  }

  interface Receiver {
    void directory(Row row);
    OutputStream file(Row row);
    void start(Payload payload);
  }

  static byte[] header(String name, long size) { return new byte[512]; }
  static int padding(long n) { return (int) ((512 - (n % 512)) % 512); }
  static void expect(DataInputStream in, byte[] expected, int n) {}
  static byte[] bytes(DataInputStream in, int n) { return new byte[n]; }
  static IOException invalid() { return new IOException("The archive contains an invalid or unsupported payload."); }
}
