package noca

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** What it is doing right now, up with the notifications: silent, so that nothing of it covers the app it works in. */
class Status(private val c: Context) {
    private val board = c.getSystemService(NotificationManager::class.java)

    init {
        board.createNotificationChannel(NotificationChannel("work", "What it is doing", NotificationManager.IMPORTANCE_LOW).apply {
            description = "While it carries out a command, and what came of it"
            setShowBadge(false)
        })
    }

    private fun note(title: String, text: String) = Notification.Builder(c, "work").setSmallIcon(R.drawable.small).setColor(INK).setContentTitle(title).setContentText(text)
        .setStyle(Notification.BigTextStyle().bigText(text)).setOnlyAlertOnce(true).setVisibility(Notification.VISIBILITY_PRIVATE)
        .setContentIntent(PendingIntent.getActivity(c, 0, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE))

    fun working(command: String, step: String, began: Long) = show(note(step, "\u201c$command\u201d").setOngoing(true).setProgress(0, 0, true).setWhen(began).setShowWhen(true).setUsesChronometer(true)
        .addAction(Notification.Action.Builder(null, "Stop", PendingIntent.getBroadcast(c, 1, Intent(c, StopIt::class.java), PendingIntent.FLAG_IMMUTABLE)).build()))

    fun done(command: String, reply: String) = show(note(reply, "\u201c$command\u201d").setAutoCancel(true).setTimeoutAfter(600_000))
    fun clear() = board.cancel(1)

    private fun show(b: Notification.Builder) { runCatching { board.notify(1, b.build()) } }
}

/** The Stop button of that notification. */
class StopIt : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) { Hands.me?.bubble?.cancel() }
}
