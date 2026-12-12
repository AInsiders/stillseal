package org.stillseal.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;
import java.lang.reflect.Field;
import java.util.ArrayList;

/**
 * Receives a file shared from another app and hands it to the existing drop path
 * once the page can ask whether to encrypt or decrypt it.
 */
final class ShareIntake {
  private static final int ATTEMPTS = 40;
  private static final Object LOCK = new Object();
  private static Uri pending;
  private static boolean pageReady;
  private static int shareMarks;

  private ShareIntake() {}

  static void capture(Activity activity) {
    Intent intent = activity.getIntent();
    if (intent == null) return;
    String action = intent.getAction();
    boolean single = Intent.ACTION_SEND.equals(action);
    boolean multiple = Intent.ACTION_SEND_MULTIPLE.equals(action);
    if (!single && !multiple) return;
    Uri uri = null;
    String problem = null;
    if (multiple) {
      ArrayList<Uri> list = streams(intent);
      if (list == null || list.size() != 1) problem = "Share one file at a time.";
      else uri = list.get(0);
    } else {
      uri = stream(intent);
      if (uri == null) problem = "Share a file to encrypt or decrypt it.";
    }
    intent.setAction(Intent.ACTION_MAIN);
    intent.removeExtra(Intent.EXTRA_STREAM);
    intent.setClipData(null);
    activity.setIntent(intent);
    if (problem != null || uri == null || !"content".equals(uri.getScheme())) {
      toast(activity, problem != null ? problem : "Share a file to encrypt or decrypt it.");
      return;
    }
    try {
      activity.getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
    } catch (SecurityException ignored) {
      // A normal share grant lasts for this activity even when it is not persistable.
    }
    synchronized (LOCK) {
      pending = uri;
    }
  }

  static void markReady(Activity activity) {
    pageReady = true;
    onForeground(activity);
  }

  static void onForeground(Activity activity) {
    if (!pageReady) return;
    AppBridge bridge = bridge(activity);
    if (bridge == null) return;
    activity.runOnUiThread(() -> deliver(activity, bridge, 0));
  }

  static boolean takeShareMark() {
    synchronized (LOCK) {
      if (shareMarks <= 0) return false;
      shareMarks--;
      return true;
    }
  }

  private static void deliver(Activity activity, AppBridge bridge, int attempt) {
    Uri uri;
    synchronized (LOCK) {
      uri = pending;
    }
    if (uri == null) return;
    if (busy(bridge) && attempt < ATTEMPTS) {
      new Handler(Looper.getMainLooper()).postDelayed(() -> deliver(activity, bridge, attempt + 1), 50);
      return;
    }
    synchronized (LOCK) {
      if (pending != uri) return;
      pending = null;
      if (busy(bridge)) {
        toast(activity, "StillSeal is busy. Share the file again.");
        return;
      }
      shareMarks++;
    }
    bridge.drop(uri, null);
  }

  private static void toast(Activity activity, String message) {
    Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
  }

  private static boolean busy(AppBridge bridge) {
    try {
      Field field = bridge.getClass().getDeclaredField("active");
      field.setAccessible(true);
      return field.get(bridge) != null;
    } catch (ReflectiveOperationException unavailable) {
      return false;
    }
  }

  private static AppBridge bridge(Activity activity) {
    try {
      Field field = activity.getClass().getDeclaredField("bridge");
      field.setAccessible(true);
      Object value = field.get(activity);
      return value instanceof AppBridge ? (AppBridge) value : null;
    } catch (ReflectiveOperationException unavailable) {
      return null;
    }
  }

  @SuppressWarnings("deprecation")
  private static Uri stream(Intent intent) {
    Uri direct = Build.VERSION.SDK_INT >= 33
        ? intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class)
        : intent.getParcelableExtra(Intent.EXTRA_STREAM);
    if (direct != null) return direct;
    ClipData clip = intent.getClipData();
    if (clip != null && clip.getItemCount() == 1) {
      Uri clipped = clip.getItemAt(0).getUri();
      if (clipped != null) return clipped;
    }
    return intent.getData();
  }

  @SuppressWarnings("deprecation")
  private static ArrayList<Uri> streams(Intent intent) {
    ArrayList<Uri> listed = Build.VERSION.SDK_INT >= 33
        ? intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri.class)
        : intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
    if (listed != null && !listed.isEmpty()) return listed;
    ClipData clip = intent.getClipData();
    if (clip == null) return null;
    ArrayList<Uri> fromClip = new ArrayList<>();
    for (int i = 0; i < clip.getItemCount(); i++) {
      Uri uri = clip.getItemAt(i).getUri();
      if (uri != null) fromClip.add(uri);
    }
    return fromClip.isEmpty() ? null : fromClip;
  }
}
