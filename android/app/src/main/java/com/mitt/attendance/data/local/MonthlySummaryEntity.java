package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;

/** Monthly attendance aggregate synchronized from GET /me/history. */
@Entity(tableName = "monthly_summary", primaryKeys = {"ownerUsn", "month"})
public class MonthlySummaryEntity {

    @NonNull
    public String ownerUsn = "";

    @NonNull
    public String month = ""; // yyyy-MM

    public String label;
    public int present;
    public int absent;
    public int excused;
    public int classes;
    public Double percent;
    public long lastSyncedAt;
}
