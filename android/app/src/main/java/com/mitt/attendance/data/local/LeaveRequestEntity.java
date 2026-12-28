package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.Index;
import androidx.room.PrimaryKey;

/**
 * Leave certificate record: represents both server-synced leaves and locally queued
 * offline drafts (syncState = PENDING_UPLOAD | SYNCED | FAILED).
 */
@Entity(
        tableName = "leave_requests",
        indices = {@Index({"ownerUsn", "syncState"})}
)
public class LeaveRequestEntity {

    public static final String SYNC_SYNCED = "SYNCED";
    public static final String SYNC_PENDING = "PENDING_UPLOAD";
    public static final String SYNC_FAILED = "FAILED";

    @PrimaryKey
    @NonNull
    public String localId = "";

    @NonNull
    public String ownerUsn = "";

    public Integer serverId;
    public String startDate;
    public String endDate;
    public int days;
    public String reason;
    public String fileName;
    public String fileLocalPath;
    public String status;       // pending_sync | pending | approved | rejected
    public String stage;        // Waiting to sync | Being checked | Waiting for review | Approved | Rejected
    public int classesCovered;
    public Integer classesToExcuse;
    public int correctedCount;
    public String reviewNote;
    public String createdAt;
    public String syncState;
    public String lastError;
}
