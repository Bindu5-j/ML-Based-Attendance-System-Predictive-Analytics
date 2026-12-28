package com.mitt.attendance.data.local;

import android.content.Context;

import androidx.annotation.NonNull;
import androidx.room.Database;
import androidx.room.Room;
import androidx.room.RoomDatabase;
import androidx.room.migration.Migration;
import androidx.sqlite.db.SupportSQLiteDatabase;

/**
 * Primary offline-first Room database storing authenticated student profiles, attendance,
 * subject breakdown, history, ML predictions, notifications, and offline submission queues.
 */
@Database(
        entities = {
                StudentProfileEntity.class,
                SubjectAttendanceEntity.class,
                AttendanceHistoryEntity.class,
                MonthlySummaryEntity.class,
                PredictionSnapshotEntity.class,
                AbsenceRequestEntity.class,
                LeaveRequestEntity.class,
                NotificationEntity.class
        },
        version = 3,
        exportSchema = false
)
public abstract class AppDatabase extends RoomDatabase {

    private static volatile AppDatabase INSTANCE;

    private static final Migration MIGRATION_2_3 = new Migration(2, 3) {
        @Override
        public void migrate(@NonNull SupportSQLiteDatabase db) {
            db.execSQL("ALTER TABLE subject_attendance ADD COLUMN facultyName TEXT");
        }
    };

    public abstract AttendanceDao attendanceDao();

    public abstract SubmissionDao submissionDao();

    public static AppDatabase getInstance(Context context) {
        if (INSTANCE == null) {
            synchronized (AppDatabase.class) {
                if (INSTANCE == null) {
                    INSTANCE = Room.databaseBuilder(
                                    context.getApplicationContext(),
                                    AppDatabase.class,
                                    "mitt_attendance_offline.db")
                            .addMigrations(MIGRATION_2_3)
                            .fallbackToDestructiveMigration()
                            .build();
                }
            }
        }
        return INSTANCE;
    }
}
