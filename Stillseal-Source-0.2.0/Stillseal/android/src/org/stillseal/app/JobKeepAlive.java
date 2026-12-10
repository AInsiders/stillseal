package org.stillseal.app;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.widget.Toast;
import org.stillseal.app.AppBridge.Job;

/** Starts the encrypt foreground service and the notification permission prompt. */
final class JobKeepAlive {
  static final int NOTIFY_REQUEST = 0x22;
  private static volatile Context app;
  private static volatile AppBridge active;
  private static volatile Job current;
  private static volatile boolean running;
  private static volatile boolean warned;

  private JobKeepAlive() {}

  static boolean protects(Job job) {
    if (job == null || job.op == null) return false;
    return "encrypt".equals(job.op) || "decrypt".equals(job.op);
  }

  static boolean isRunning() { return running; }

  static AppBridge bridge() { return active; }

  static Job job() { return current; }

  static void begin(AppBridge bridge, Job job) {
    if (!protects(job)) return;
    MainActivity host = bridge.host();
    app = host.getApplicationContext();
    active = bridge;
    current = job;
    running = true;
    String text;
    if ("encrypt".equals(job.op) && job.data != null && "folder".equals(job.data.optString("mode")))
      text = "Zipping folder…";
    else if ("encrypt".equals(job.op)) text = "Encrypting…";
    else text = "Decrypting…";
    try {
      EncryptKeepAliveService.start(host, text);
    } catch (RuntimeException ignored) {
      // In-app work continues even if the system refuses a background start.
    }
    if (!notificationsGranted(host) && !warned) {
      warned = true;
      host.runOnUiThread(() -> Toast.makeText(host,
          "Encryption continues in the app. Allow notifications to keep encrypting after you leave StillSeal.",
          Toast.LENGTH_LONG).show());
    }
  }

  static void progress(AppBridge bridge, Job job, int percent, String message) {
    Context context = app;
    if (context != null && message != null) {
      try {
        EncryptKeepAliveService.update(context, message, percent);
      } catch (RuntimeException ignored) {
      }
    }
    if (bridge == null) bridge = active;
    if (job == null) job = current;
    if (bridge == null || job == null) return;
    final AppBridge emitBridge = bridge;
    final Job emitJob = job;
    final int emitPercent = percent;
    final String emitMessage = message;
    MainActivity host = emitBridge.host();
    host.runOnUiThread(() -> {
      try {
        emitBridge.emitProgress(emitJob, emitPercent, emitMessage);
      } catch (RuntimeException ignored) {
      }
    });
  }

  static void end() {
    running = false;
    current = null;
    active = null;
    Context context = app;
    if (context != null) {
      try {
        EncryptKeepAliveService.stop(context);
      } catch (RuntimeException ignored) {
      }
    }
  }

  static void requestNotificationPermission(Activity activity) {
    if (Build.VERSION.SDK_INT < 33) return;
    if (activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
        == PackageManager.PERMISSION_GRANTED) return;
    activity.requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, NOTIFY_REQUEST);
  }

  static boolean notificationsGranted(Context context) {
    if (Build.VERSION.SDK_INT < 33) return true;
    return context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
        == PackageManager.PERMISSION_GRANTED;
  }
}
