-- MySQL schema for the ML Attendance System (generated from app/models.py).
-- You normally do NOT need to run this: the backend creates missing tables on startup.
-- It is provided for review, documentation and manual setup.

CREATE DATABASE IF NOT EXISTS attendance_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE attendance_db;


CREATE TABLE app_settings (
	`key` VARCHAR(50) NOT NULL, 
	value VARCHAR(200) NOT NULL, 
	PRIMARY KEY (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE students (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	usn VARCHAR(20) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	department VARCHAR(20) NOT NULL, 
	semester INTEGER NOT NULL, 
	section VARCHAR(5) NOT NULL, 
	email VARCHAR(120), 
	parent_name VARCHAR(120) NOT NULL, 
	parent_phone VARCHAR(15) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	face_consent BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_students_class ON students (department, semester, section);
CREATE INDEX ix_students_department ON students (department);
CREATE UNIQUE INDEX ix_students_usn ON students (usn);


CREATE TABLE subjects (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(20) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	department VARCHAR(20) NOT NULL, 
	semester INTEGER NOT NULL, 
	planned_sessions INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE face_embeddings (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	embedding BLOB NOT NULL, 
	model_name VARCHAR(50) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_face_embeddings_student_id ON face_embeddings (student_id);


CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	channel VARCHAR(10) NOT NULL, 
	phone_masked VARCHAR(20) NOT NULL, 
	message VARCHAR(500) NOT NULL, 
	attendance_percent FLOAT NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	provider VARCHAR(20) NOT NULL, 
	provider_ref VARCHAR(100), 
	error VARCHAR(300), 
	triggered_by VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	sent_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_notifications_created_at ON notifications (created_at);
CREATE INDEX ix_notifications_student_id ON notifications (student_id);


CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	username VARCHAR(50) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	is_active BOOL NOT NULL, 
	must_change_password BOOL NOT NULL, 
	student_id INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (student_id), 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE UNIQUE INDEX ix_users_username ON users (username);


CREATE TABLE announcements (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(120) NOT NULL, 
	body VARCHAR(1000) NOT NULL, 
	department VARCHAR(20), 
	semester INTEGER, 
	section VARCHAR(5), 
	important BOOL NOT NULL, 
	created_by INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_announcements_created_at ON announcements (created_at);
CREATE INDEX ix_announcements_department ON announcements (department);


CREATE TABLE class_sessions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	subject_id INTEGER NOT NULL, 
	section VARCHAR(5) NOT NULL, 
	session_date DATE NOT NULL, 
	start_time TIME NOT NULL, 
	topic VARCHAR(200), 
	faculty_id INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	created_at DATETIME NOT NULL, 
	closed_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_session_slot UNIQUE (subject_id, section, session_date, start_time), 
	FOREIGN KEY(subject_id) REFERENCES subjects (id), 
	FOREIGN KEY(faculty_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_class_sessions_session_date ON class_sessions (session_date);
CREATE INDEX ix_class_sessions_subject_id ON class_sessions (subject_id);


CREATE TABLE leave_requests (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	student_id INTEGER NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	reason TEXT NOT NULL, 
	file_path VARCHAR(255) NOT NULL, 
	file_name VARCHAR(200) NOT NULL, 
	file_type VARCHAR(50) NOT NULL, 
	file_sha256 VARCHAR(64) NOT NULL, 
	analysis_status VARCHAR(15) NOT NULL, 
	verdict VARCHAR(25), 
	extracted_json MEDIUMTEXT, 
	indicators_json MEDIUMTEXT, 
	ocr_text MEDIUMTEXT, 
	ela_path VARCHAR(255), 
	status VARCHAR(12) NOT NULL, 
	reviewer_id INTEGER, 
	review_note VARCHAR(500), 
	verified_manually BOOL NOT NULL, 
	corrected_count INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	reviewed_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_leave_requests_file_sha256 ON leave_requests (file_sha256);
CREATE INDEX ix_leave_requests_student_id ON leave_requests (student_id);


CREATE TABLE notice_reads (
	user_id INTEGER NOT NULL, 
	seen_at DATETIME NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;



CREATE TABLE teacher_assignments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	teacher_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	section VARCHAR(5) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_teacher_subject_section UNIQUE (teacher_id, subject_id, section), 
	FOREIGN KEY(teacher_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_teacher_assignments_subject_id ON teacher_assignments (subject_id);
CREATE INDEX ix_teacher_assignments_teacher_id ON teacher_assignments (teacher_id);


CREATE TABLE timetable_slots (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	department VARCHAR(20) NOT NULL, 
	semester INTEGER NOT NULL, 
	section VARCHAR(5) NOT NULL, 
	weekday INTEGER NOT NULL, 
	start_time TIME NOT NULL, 
	end_time TIME NOT NULL, 
	subject_id INTEGER NOT NULL, 
	teacher_id INTEGER, 
	room VARCHAR(30), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_timetable_class_period UNIQUE (department, semester, section, weekday, start_time), 
	FOREIGN KEY(subject_id) REFERENCES subjects (id) ON DELETE CASCADE, 
	FOREIGN KEY(teacher_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_timetable_class_day ON timetable_slots (department, semester, section, weekday);
CREATE INDEX ix_timetable_slots_subject_id ON timetable_slots (subject_id);
CREATE INDEX ix_timetable_slots_teacher_id ON timetable_slots (teacher_id);


CREATE TABLE attendance (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	session_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	method VARCHAR(15) NOT NULL, 
	confidence FLOAT, 
	marked_at DATETIME NOT NULL, 
	marked_by INTEGER, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_attendance_student_session UNIQUE (session_id, student_id), 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id) ON DELETE CASCADE, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE, 
	FOREIGN KEY(marked_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_attendance_session_id ON attendance (session_id);
CREATE INDEX ix_attendance_student_id ON attendance (student_id);


CREATE TABLE absence_requests (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	attendance_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	reason TEXT NOT NULL, 
	attachment_path VARCHAR(255), 
	attachment_name VARCHAR(200), 
	attachment_type VARCHAR(50), 
	status VARCHAR(10) NOT NULL, 
	reviewer_id INTEGER, 
	review_note VARCHAR(500), 
	created_at DATETIME NOT NULL, 
	reviewed_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(attendance_id) REFERENCES attendance (id) ON DELETE CASCADE, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_absence_requests_attendance_id ON absence_requests (attendance_id);
CREATE INDEX ix_absence_requests_student_id ON absence_requests (student_id);


CREATE TABLE attendance_audit (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	attendance_id INTEGER, 
	session_id INTEGER NOT NULL, 
	student_id INTEGER NOT NULL, 
	old_status VARCHAR(10), 
	new_status VARCHAR(10) NOT NULL, 
	source VARCHAR(30) NOT NULL, 
	reference VARCHAR(100), 
	changed_by INTEGER, 
	note VARCHAR(300), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(attendance_id) REFERENCES attendance (id) ON DELETE SET NULL, 
	FOREIGN KEY(session_id) REFERENCES class_sessions (id) ON DELETE CASCADE, 
	FOREIGN KEY(student_id) REFERENCES students (id) ON DELETE CASCADE, 
	FOREIGN KEY(changed_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_attendance_audit_attendance_id ON attendance_audit (attendance_id);
CREATE INDEX ix_attendance_audit_created_at ON attendance_audit (created_at);
CREATE INDEX ix_attendance_audit_session_id ON attendance_audit (session_id);
CREATE INDEX ix_attendance_audit_student_id ON attendance_audit (student_id);
