package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.PrimaryKey;

/** Synchronized student profile, overall attendance counters, and latest sync timestamp. */
@Entity(tableName = "student_profile")
public class StudentProfileEntity {

    @PrimaryKey
    @NonNull
    public String ownerUsn = "";

    public int studentId;
    public String fullName;
    public String department;
    public int semester;
    public String section;
    public String email;
    public double threshold;
    public int pendingRequests;

    public int overallHeld;
    public int overallAttended;
    public int overallPresent;
    public int overallAbsent;
    public int overallExcused;
    public int overallRemaining;
    public int overallConsecAbsences;

    public Double overallPercent;
    public Double overallProjectedPercent;
    public Double overallMaxPossiblePercent;
    public Double overallShortageProb;
    public Double overallMlPredictedPercent;
    public Double overallRecentRate;

    public Integer overallClassesNeeded;
    public Integer overallCanMiss;
    public String overallRiskLevel;

    public boolean modelAvailable;
    public String modelChosenName;
    public boolean modelSynthetic;

    public String patternsJson;
    public long lastSyncedAt;
}
