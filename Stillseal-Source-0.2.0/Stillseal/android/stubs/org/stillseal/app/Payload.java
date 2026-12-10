package org.stillseal.app;

import java.util.ArrayList;

/** Compiler view of the fields in the recovered APK. Excluded from the rebuilt DEX. */
final class Payload {
  String root;
  int version;
  ArrayList<Row> rows;
  static final class Row {
    String path;
  }
}
