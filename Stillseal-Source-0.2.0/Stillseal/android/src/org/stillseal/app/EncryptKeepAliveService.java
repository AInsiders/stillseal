package org.stillseal.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

/** Foreground service so encrypt and shred keep running after the user leaves the activity. */
public final class EncryptKeepAliveService extends Service {
  static final String CHANNEL = "stillseal-encrypt";
  static final int NOTICE = 0x51E1;
  private static final String ACTION_START = "org.stillseal.app.KEEP_ALIVE_START";
  private static final String ACTION_UPDATE = "org.stillseal.app.KEEP_ALIVE_UPDATE";
  private static final String ACTION_STOP = "org.stillseal.app.KEEP_ALIVE_STOP";
  private static final String EXTRA_TEXT = "text";
  private static final String EXTRA_PERCENT = "percent";

  public static void start(Context context, String text) {
    Intent intent = new Intent(context, EncryptKeepAliveService.class).setAction(ACTION_START);
    intent.putExtra(EXTRA_TEXT, text);
    intent.putExtra(EXTRA_PERCENT, -1);
    if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent);
    else context.startService(intent);
  }

  public static void update(Context context, String text, int percent) {
    NotificationManager manager = context.getSystemService(NotificationManager.class);
    if (manager == null) return;
    manager.notify(NOTICE, buildNotification(context, text, percent));
  }

  public static void stop(Context context) {
    context.stopService(new Intent(context, EncryptKeepAliveService.class).setAction(ACTION_STOP));
  }

  @Override public IBinder onBind(Intent intent) { return null; }

  @Override public void onCreate() {
    super.onCreate();
    FolderZip.cleanupAbandoned(getCacheDir());
  }

  @Override public int onStartCommand(Intent intent, int flags, int startId) {
    String action = intent == null ? ACTION_START : intent.getAction();
    if (ACTION_STOP.equals(action)) {
      stopForeground(true);
      stopSelf();
      return START_NOT_STICKY;
    }
    String text = intent == null ? "Encrypting…" : intent.getStringExtra(EXTRA_TEXT);
    if (text == null || text.isEmpty()) text = "Encrypting…";
    int percent = intent == null ? -1 : intent.getIntExtra(EXTRA_PERCENT, -1);
    Notification notice = buildNotification(this, text, percent);
    if (Build.VERSION.SDK_INT >= 34) {
      startForeground(NOTICE, notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
    } else {
      startForeground(NOTICE, notice);
    }
    return START_NOT_STICKY;
  }

  private static Notification buildNotification(Context context, String text, int percent) {
    NotificationManager manager = context.getSystemService(NotificationManager.class);
    if (manager.getNotificationChannel(CHANNEL) == null) {
      NotificationChannel channel = new NotificationChannel(CHANNEL, "Encryption",
          NotificationManager.IMPORTANCE_LOW);
      channel.setDescription("Shown while StillSeal encrypts or shreds a file.");
      channel.setShowBadge(false);
      manager.createNotificationChannel(channel);
    }
    Notification.Builder builder = new Notification.Builder(context, CHANNEL)
        .setContentTitle("StillSeal")
        .setContentText(text)
        .setSmallIcon(context.getApplicationInfo().icon)
        .setOngoing(true)
        .setOnlyAlertOnce(true)
        .setCategory(Notification.CATEGORY_PROGRESS);
    if (Build.VERSION.SDK_INT >= 31) {
      builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
    }
    if (percent >= 0) builder.setProgress(100, Math.min(100, percent), false);
    else builder.setProgress(100, 0, true);
    return builder.build();
  }
}
