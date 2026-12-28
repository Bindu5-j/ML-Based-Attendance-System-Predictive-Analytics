package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;

/** Synchronized student notification history stored locally for offline reading. */
@Entity(tableName = "notifications", primaryKeys = {"ownerUsn", "noticeId"})
public class NotificationEntity {

    @NonNull
    public String ownerUsn = "";

    @NonNull
    public String noticeId = "";

    public String kind;
    public String title;
    public String body;
    public String fromAuthor;
    public String createdAt;
    public boolean important;
}
