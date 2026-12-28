package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.Index;
import androidx.room.PrimaryKey;

/**
 * Absence explanation record: represents both server-synced requests and locally queued
 * offline submissions (syncState = PENDING_UPLOAD | SYNCED | FAILED).
 */
@Entity(
        tableName = "absence_requests",
        indices = {
                @Index({"ownerUsn", "syncState"}),
                @Index({"ownerUsn", "attendanceId"})
        }
)
public class AbsenceRequestEntity {

    public static final String SYNC_SYNCED = "SYNCED";
    public static final String SYNC_PENDING = "PENDING_UPLOAD";
    public static final String SYNC_FAILED = "FAILED";

    @PrimaryKey
    @NonNull
    public String localId = "";

    @NonNull
    public String ownerUsn = "";

    public Integer serverId;
    public int attendanceId;
    public String subjectCode;
    public String subjectName;
    public String sessionDate;
    public String reason;
    public boolean hasAttachment;
    public String attachmentName;
    public String attachmentLocalPath;
    public String status;       // pending_sync | pending | approved | rejected
    public String reviewNote;
    public String reviewerName;
    public String createdAt;
    public String syncState;
    public String lastError;
}
