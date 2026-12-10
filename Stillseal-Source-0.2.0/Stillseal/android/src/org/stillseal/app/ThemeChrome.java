package org.stillseal.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.os.Build;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;

/** The WebView's palette, scoped to the activity's content frame and its dialogs. */
final class ThemeChrome {
  private final int card, ink, accent;

  private ThemeChrome(int card, int ink, int accent) {
    this.card = 0xff000000 | card;
    this.ink = 0xff000000 | ink;
    this.accent = 0xff000000 | accent;
  }

  private static View frame(Activity activity) {
    ViewGroup content = activity.findViewById(android.R.id.content);
    return content == null ? null : content.getChildAt(0);
  }

  static void apply(Activity activity, int paper, int card, int ink, int accent) {
    activity.runOnUiThread(() -> {
      int color = 0xff000000 | paper;
      View frame = frame(activity);
      if (frame == null) return;
      frame.setTag(new ThemeChrome(card, ink, accent));
      frame.setBackgroundColor(color);
      if (Build.VERSION.SDK_INT < 35) {
        activity.getWindow().setStatusBarColor(color);
        activity.getWindow().setNavigationBarColor(color);
      }
    });
  }

  static void styleDialog(Activity activity, AlertDialog dialog) {
    View frame = frame(activity);
    if (frame == null || !(frame.getTag() instanceof ThemeChrome)) return;
    ThemeChrome theme = (ThemeChrome) frame.getTag();
    View decor = dialog.getWindow().getDecorView();
    Drawable background = decor.getBackground();
    if (background != null) background.mutate().setTint(theme.card);
    else decor.setBackgroundColor(theme.card);
    theme.styleText(decor);
  }

  private void styleText(View view) {
    if (view instanceof TextView) {
      ((TextView) view).setTextColor(view instanceof Button ? accent : ink);
      if (view instanceof EditText) {
        ((EditText) view).setBackgroundTintList(ColorStateList.valueOf(accent));
        ((EditText) view).setHighlightColor((accent & 0x00ffffff) | 0x66000000);
      }
    } else if (view instanceof ViewGroup) {
      ViewGroup group = (ViewGroup) view;
      for (int i = 0; i < group.getChildCount(); i++) styleText(group.getChildAt(i));
    }
  }
}
