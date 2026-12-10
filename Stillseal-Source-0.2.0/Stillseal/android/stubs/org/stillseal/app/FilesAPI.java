package org.stillseal.app;

import android.content.Context;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.atomic.AtomicBoolean;

/** Compiler view of FilesAPI. Excluded from the rebuilt DEX. */
final class FilesAPI {
  static final class Doc {
    final String name = "";
    final Uri uri = null;
    final long size = -1;
    final long modified = 0;
  }

  static void local(Context context, Uri uri) {}
  static Doc inspect(Context context, Uri uri) { return new Doc(); }
  static ParcelFileDescriptor open(Context context, Uri uri, String mode) { return null; }
  static void check(AtomicBoolean cancel) {}
  static void copy(InputStream in, OutputStream out, long n, AtomicBoolean cancel) {}
}
