
-- Library Management System SQLite Schema
-- Safe, idempotent initialization (preserves all existing records).

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'Member'
        CHECK (role IN ('Admin', 'Librarian', 'Member')),
    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP)
);

CREATE TRIGGER IF NOT EXISTS trg_users_updated_at
AFTER UPDATE ON users
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE users
    SET updated_at = CURRENT_TIMESTAMP
    WHERE id = OLD.id;
END;

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP)
);

CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    publisher TEXT,
    publication_year INTEGER,
    category_id INTEGER,
    total_copies INTEGER NOT NULL DEFAULT 0
        CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL DEFAULT 0
        CHECK (
            available_copies >= 0
            AND available_copies <= total_copies
        ),
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (category_id)
        REFERENCES categories (id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TRIGGER IF NOT EXISTS trg_books_updated_at
AFTER UPDATE ON books
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE books
    SET updated_at = CURRENT_TIMESTAMP
    WHERE id = OLD.id;
END;

CREATE TABLE IF NOT EXISTS borrow_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    book_id INTEGER NOT NULL,
    borrowed_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    due_date TEXT NOT NULL,
    returned_at TEXT,
    status TEXT NOT NULL DEFAULT 'borrowed'
        CHECK (status IN ('borrowed', 'returned', 'overdue')),
    FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (book_id)
        REFERENCES books (id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

-- Reservations table
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    book_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'ready', 'fulfilled', 'cancelled', 'expired')),
    reserved_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    expires_at TEXT,
    fulfilled_at TEXT,
    FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    FOREIGN KEY (book_id)
        REFERENCES books (id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

-- Fines table
CREATE TABLE IF NOT EXISTS fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    borrow_record_id INTEGER NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    days_overdue INTEGER NOT NULL DEFAULT 0
        CHECK (days_overdue >= 0),
    amount REAL NOT NULL DEFAULT 0.0
        CHECK (amount >= 0),
    status TEXT NOT NULL DEFAULT 'unpaid'
        CHECK (status IN ('unpaid', 'paid', 'waived')),
    notes TEXT,
    assessed_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    resolved_at TEXT,
    FOREIGN KEY (borrow_record_id)
        REFERENCES borrow_records (id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

-- Notifications table
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'system'
        CHECK (
            category IN (
                'due_soon',
                'overdue',
                'fine',
                'reservation',
                'system'
            )
        ),
    is_read INTEGER NOT NULL DEFAULT 0
        CHECK (is_read IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

-- Audit logs table
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER,
    details TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (actor_user_id)
        REFERENCES users (id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

-- Books indexes
CREATE INDEX IF NOT EXISTS idx_books_title
ON books (title);

CREATE INDEX IF NOT EXISTS idx_books_author
ON books (author);

CREATE INDEX IF NOT EXISTS idx_books_category_id
ON books (category_id);

-- Borrow records indexes
CREATE INDEX IF NOT EXISTS idx_borrow_records_user_id
ON borrow_records (user_id);

CREATE INDEX IF NOT EXISTS idx_borrow_records_book_id
ON borrow_records (book_id);

CREATE INDEX IF NOT EXISTS idx_borrow_records_status
ON borrow_records (status);

-- Reservations indexes
CREATE INDEX IF NOT EXISTS idx_reservations_user_id
ON reservations (user_id);

CREATE INDEX IF NOT EXISTS idx_reservations_book_id
ON reservations (book_id);

CREATE INDEX IF NOT EXISTS idx_reservations_status
ON reservations (status);

-- Fines indexes
CREATE INDEX IF NOT EXISTS idx_fines_user_id
ON fines (user_id);

CREATE INDEX IF NOT EXISTS idx_fines_status
ON fines (status);

-- Notifications indexes
CREATE INDEX IF NOT EXISTS idx_notifications_user_id
ON notifications (user_id);

CREATE INDEX IF NOT EXISTS idx_notifications_is_read
ON notifications (is_read);


CREATE TABLE IF NOT EXISTS privacy_requests (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 request_type TEXT NOT NULL CHECK(request_type IN ('account_closure','data_correction')),
 details TEXT,
 status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted','under_review','completed','rejected')),
 reviewed_by INTEGER,
 staff_note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(reviewed_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_privacy_requests_status ON privacy_requests(status,created_at);


CREATE TABLE IF NOT EXISTS scanner_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 staff_user_id INTEGER NOT NULL,
 scan_type TEXT NOT NULL CHECK(scan_type IN ('book','member')),
 scanned_value TEXT NOT NULL,
 matched_record_id INTEGER,
 outcome TEXT NOT NULL CHECK(outcome IN ('matched','not_found')),
 scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(staff_user_id) REFERENCES users(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_scanner_events_staff_date ON scanner_events(staff_user_id,scanned_at);
CREATE INDEX IF NOT EXISTS idx_scanner_events_value ON scanner_events(scan_type,scanned_value);


CREATE TABLE IF NOT EXISTS library_hours (
 weekday INTEGER PRIMARY KEY CHECK(weekday BETWEEN 0 AND 6),
 opens_at TEXT,
 closes_at TEXT,
 is_closed INTEGER NOT NULL DEFAULT 0 CHECK(is_closed IN (0,1)),
 updated_by INTEGER,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK((is_closed=1 AND opens_at IS NULL AND closes_at IS NULL) OR (is_closed=0 AND opens_at IS NOT NULL AND closes_at IS NOT NULL AND closes_at>opens_at)),
 FOREIGN KEY(updated_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS library_closures (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 closure_date TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL,
 reason TEXT,
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_library_closures_date ON library_closures(closure_date);


CREATE TABLE IF NOT EXISTS library_shelves (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shelf_code TEXT NOT NULL UNIQUE,
 room TEXT,
 floor TEXT,
 section TEXT,
 capacity INTEGER NOT NULL DEFAULT 100 CHECK(capacity BETWEEN 1 AND 10000),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS book_shelf_assignments (
 book_id INTEGER PRIMARY KEY,
 shelf_id INTEGER NOT NULL,
 assigned_by INTEGER,
 assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
 FOREIGN KEY(shelf_id) REFERENCES library_shelves(id) ON DELETE RESTRICT,
 FOREIGN KEY(assigned_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_shelf_assignments_shelf ON book_shelf_assignments(shelf_id);


CREATE TABLE IF NOT EXISTS support_tickets (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 subject TEXT NOT NULL,
 category TEXT NOT NULL CHECK(category IN ('account','borrowing','reservation','fine','catalog','other')),
 description TEXT NOT NULL,
 priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high')),
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','in_progress','waiting_member','resolved','closed')),
 assigned_to INTEGER,
 resolution TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(assigned_to) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS support_ticket_messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 ticket_id INTEGER NOT NULL,
 sender_id INTEGER NOT NULL,
 message TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(ticket_id) REFERENCES support_tickets(id) ON DELETE CASCADE,
 FOREIGN KEY(sender_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_support_ticket_queue ON support_tickets(status,priority,updated_at);


CREATE TABLE IF NOT EXISTS digital_resources (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 creator TEXT,
 resource_type TEXT NOT NULL CHECK(resource_type IN ('ebook','journal','research_paper','audio','video','reference','other')),
 description TEXT,
 access_url TEXT NOT NULL,
 category_id INTEGER,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE SET NULL,
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS digital_resource_access (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 resource_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 accessed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(resource_id) REFERENCES digital_resources(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_digital_resources_active_type ON digital_resources(is_active,resource_type);
CREATE INDEX IF NOT EXISTS idx_digital_access_resource ON digital_resource_access(resource_id,accessed_at);


CREATE TABLE IF NOT EXISTS book_maintenance (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 book_id INTEGER NOT NULL,
 reported_by INTEGER NOT NULL,
 assigned_to INTEGER,
 issue_type TEXT NOT NULL CHECK(issue_type IN ('damaged','missing_pages','binding','barcode','other')),
 description TEXT NOT NULL,
 priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high','urgent')),
 status TEXT NOT NULL DEFAULT 'reported' CHECK(status IN ('reported','under_review','in_repair','resolved','rejected')),
 resolution_note TEXT,
 reported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 resolved_at TEXT,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE RESTRICT,
 FOREIGN KEY(reported_by) REFERENCES users(id) ON DELETE RESTRICT,
 FOREIGN KEY(assigned_to) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_book_maintenance_status ON book_maintenance(status,priority,reported_at);


CREATE TABLE IF NOT EXISTS reading_challenges (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 description TEXT,
 target_books INTEGER NOT NULL CHECK(target_books BETWEEN 1 AND 500),
 starts_on TEXT NOT NULL,
 ends_on TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','active','completed','cancelled')),
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(ends_on>=starts_on),
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS challenge_participants (
 challenge_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(challenge_id,user_id),
 FOREIGN KEY(challenge_id) REFERENCES reading_challenges(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_challenges_status_dates ON reading_challenges(status,starts_on,ends_on);


CREATE TABLE IF NOT EXISTS library_rooms (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL UNIQUE,
 location TEXT,
 capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 200),
 equipment TEXT,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS room_bookings (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 room_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 starts_at TEXT NOT NULL,
 ends_at TEXT NOT NULL,
 purpose TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'confirmed' CHECK(status IN ('confirmed','cancelled','completed')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(room_id) REFERENCES library_rooms(id) ON DELETE RESTRICT,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 CHECK(ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS idx_room_bookings_slot ON room_bookings(room_id,status,starts_at,ends_at);
CREATE INDEX IF NOT EXISTS idx_room_bookings_user ON room_bookings(user_id,status);


CREATE TABLE IF NOT EXISTS borrow_renewals (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 borrow_record_id INTEGER NOT NULL,
 renewed_by INTEGER NOT NULL,
 previous_due_date TEXT NOT NULL,
 new_due_date TEXT NOT NULL,
 renewal_number INTEGER NOT NULL,
 renewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(borrow_record_id) REFERENCES borrow_records(id) ON DELETE CASCADE,
 FOREIGN KEY(renewed_by) REFERENCES users(id) ON DELETE RESTRICT,
 UNIQUE(borrow_record_id,renewal_number)
);
CREATE INDEX IF NOT EXISTS idx_borrow_renewals_record ON borrow_renewals(borrow_record_id);


CREATE TABLE IF NOT EXISTS acquisition_requests (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 requested_by INTEGER NOT NULL,
 title TEXT NOT NULL,
 author TEXT NOT NULL,
 isbn TEXT,
 quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 500),
 estimated_cost REAL NOT NULL DEFAULT 0 CHECK(estimated_cost>=0),
 supplier TEXT,
 notes TEXT,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','received')),
 reviewed_by INTEGER,
 review_note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(requested_by) REFERENCES users(id) ON DELETE RESTRICT,
 FOREIGN KEY(reviewed_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_acquisition_status ON acquisition_requests(status,created_at);


CREATE TABLE IF NOT EXISTS memberships (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL UNIQUE,
 membership_number TEXT NOT NULL UNIQUE,
 starts_on TEXT NOT NULL,
 expires_on TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended','expired')),
 updated_by INTEGER,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(updated_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_memberships_expiry ON memberships(status,expires_on);


CREATE TABLE IF NOT EXISTS reading_lists (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 name TEXT NOT NULL,
 description TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(user_id,name),
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS reading_list_books (
 reading_list_id INTEGER NOT NULL,
 book_id INTEGER NOT NULL,
 added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(reading_list_id,book_id),
 FOREIGN KEY(reading_list_id) REFERENCES reading_lists(id) ON DELETE CASCADE,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS privacy_requests (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 request_type TEXT NOT NULL CHECK(request_type IN ('account_closure','data_correction')),
 details TEXT,
 status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN ('submitted','under_review','completed','rejected')),
 reviewed_by INTEGER,
 staff_note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(reviewed_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_privacy_requests_status ON privacy_requests(status,created_at);


CREATE TABLE IF NOT EXISTS scanner_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 staff_user_id INTEGER NOT NULL,
 scan_type TEXT NOT NULL CHECK(scan_type IN ('book','member')),
 scanned_value TEXT NOT NULL,
 matched_record_id INTEGER,
 outcome TEXT NOT NULL CHECK(outcome IN ('matched','not_found')),
 scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(staff_user_id) REFERENCES users(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_scanner_events_staff_date ON scanner_events(staff_user_id,scanned_at);
CREATE INDEX IF NOT EXISTS idx_scanner_events_value ON scanner_events(scan_type,scanned_value);


CREATE TABLE IF NOT EXISTS library_hours (
 weekday INTEGER PRIMARY KEY CHECK(weekday BETWEEN 0 AND 6),
 opens_at TEXT,
 closes_at TEXT,
 is_closed INTEGER NOT NULL DEFAULT 0 CHECK(is_closed IN (0,1)),
 updated_by INTEGER,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK((is_closed=1 AND opens_at IS NULL AND closes_at IS NULL) OR (is_closed=0 AND opens_at IS NOT NULL AND closes_at IS NOT NULL AND closes_at>opens_at)),
 FOREIGN KEY(updated_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS library_closures (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 closure_date TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL,
 reason TEXT,
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_library_closures_date ON library_closures(closure_date);


CREATE TABLE IF NOT EXISTS library_shelves (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shelf_code TEXT NOT NULL UNIQUE,
 room TEXT,
 floor TEXT,
 section TEXT,
 capacity INTEGER NOT NULL DEFAULT 100 CHECK(capacity BETWEEN 1 AND 10000),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS book_shelf_assignments (
 book_id INTEGER PRIMARY KEY,
 shelf_id INTEGER NOT NULL,
 assigned_by INTEGER,
 assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
 FOREIGN KEY(shelf_id) REFERENCES library_shelves(id) ON DELETE RESTRICT,
 FOREIGN KEY(assigned_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_shelf_assignments_shelf ON book_shelf_assignments(shelf_id);


CREATE TABLE IF NOT EXISTS support_tickets (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 subject TEXT NOT NULL,
 category TEXT NOT NULL CHECK(category IN ('account','borrowing','reservation','fine','catalog','other')),
 description TEXT NOT NULL,
 priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high')),
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','in_progress','waiting_member','resolved','closed')),
 assigned_to INTEGER,
 resolution TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(assigned_to) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS support_ticket_messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 ticket_id INTEGER NOT NULL,
 sender_id INTEGER NOT NULL,
 message TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(ticket_id) REFERENCES support_tickets(id) ON DELETE CASCADE,
 FOREIGN KEY(sender_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_support_ticket_queue ON support_tickets(status,priority,updated_at);


CREATE TABLE IF NOT EXISTS digital_resources (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 creator TEXT,
 resource_type TEXT NOT NULL CHECK(resource_type IN ('ebook','journal','research_paper','audio','video','reference','other')),
 description TEXT,
 access_url TEXT NOT NULL,
 category_id INTEGER,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE SET NULL,
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS digital_resource_access (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 resource_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 accessed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(resource_id) REFERENCES digital_resources(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_digital_resources_active_type ON digital_resources(is_active,resource_type);
CREATE INDEX IF NOT EXISTS idx_digital_access_resource ON digital_resource_access(resource_id,accessed_at);


CREATE TABLE IF NOT EXISTS book_maintenance (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 book_id INTEGER NOT NULL,
 reported_by INTEGER NOT NULL,
 assigned_to INTEGER,
 issue_type TEXT NOT NULL CHECK(issue_type IN ('damaged','missing_pages','binding','barcode','other')),
 description TEXT NOT NULL,
 priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high','urgent')),
 status TEXT NOT NULL DEFAULT 'reported' CHECK(status IN ('reported','under_review','in_repair','resolved','rejected')),
 resolution_note TEXT,
 reported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 resolved_at TEXT,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE RESTRICT,
 FOREIGN KEY(reported_by) REFERENCES users(id) ON DELETE RESTRICT,
 FOREIGN KEY(assigned_to) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_book_maintenance_status ON book_maintenance(status,priority,reported_at);


CREATE TABLE IF NOT EXISTS reading_challenges (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 description TEXT,
 target_books INTEGER NOT NULL CHECK(target_books BETWEEN 1 AND 500),
 starts_on TEXT NOT NULL,
 ends_on TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','active','completed','cancelled')),
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(ends_on>=starts_on),
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS challenge_participants (
 challenge_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(challenge_id,user_id),
 FOREIGN KEY(challenge_id) REFERENCES reading_challenges(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_challenges_status_dates ON reading_challenges(status,starts_on,ends_on);


CREATE TABLE IF NOT EXISTS library_rooms (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL UNIQUE,
 location TEXT,
 capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 200),
 equipment TEXT,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS room_bookings (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 room_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 starts_at TEXT NOT NULL,
 ends_at TEXT NOT NULL,
 purpose TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'confirmed' CHECK(status IN ('confirmed','cancelled','completed')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(room_id) REFERENCES library_rooms(id) ON DELETE RESTRICT,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 CHECK(ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS idx_room_bookings_slot ON room_bookings(room_id,status,starts_at,ends_at);
CREATE INDEX IF NOT EXISTS idx_room_bookings_user ON room_bookings(user_id,status);


CREATE TABLE IF NOT EXISTS borrow_renewals (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 borrow_record_id INTEGER NOT NULL,
 renewed_by INTEGER NOT NULL,
 previous_due_date TEXT NOT NULL,
 new_due_date TEXT NOT NULL,
 renewal_number INTEGER NOT NULL,
 renewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(borrow_record_id) REFERENCES borrow_records(id) ON DELETE CASCADE,
 FOREIGN KEY(renewed_by) REFERENCES users(id) ON DELETE RESTRICT,
 UNIQUE(borrow_record_id,renewal_number)
);
CREATE INDEX IF NOT EXISTS idx_borrow_renewals_record ON borrow_renewals(borrow_record_id);


CREATE TABLE IF NOT EXISTS acquisition_requests (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 requested_by INTEGER NOT NULL,
 title TEXT NOT NULL,
 author TEXT NOT NULL,
 isbn TEXT,
 quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 500),
 estimated_cost REAL NOT NULL DEFAULT 0 CHECK(estimated_cost>=0),
 supplier TEXT,
 notes TEXT,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','received')),
 reviewed_by INTEGER,
 review_note TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(requested_by) REFERENCES users(id) ON DELETE RESTRICT,
 FOREIGN KEY(reviewed_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_acquisition_status ON acquisition_requests(status,created_at);


CREATE TABLE IF NOT EXISTS memberships (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL UNIQUE,
 membership_number TEXT NOT NULL UNIQUE,
 starts_on TEXT NOT NULL,
 expires_on TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended','expired')),
 updated_by INTEGER,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(updated_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_memberships_expiry ON memberships(status,expires_on);


CREATE TABLE IF NOT EXISTS reading_lists (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL,
 name TEXT NOT NULL,
 description TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(user_id,name),
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS reading_list_books (
 reading_list_id INTEGER NOT NULL,
 book_id INTEGER NOT NULL,
 added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(reading_list_id,book_id),
 FOREIGN KEY(reading_list_id) REFERENCES reading_lists(id) ON DELETE CASCADE,
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS book_reviews (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 book_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 review TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(book_id,user_id),
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_book_reviews_book ON book_reviews(book_id);


CREATE TABLE IF NOT EXISTS library_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 description TEXT,
 starts_at TEXT NOT NULL,
 capacity INTEGER NOT NULL CHECK (capacity > 0),
 status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','cancelled','completed')),
 created_by INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS event_registrations (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 event_id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'registered' CHECK (status IN ('registered','cancelled')),
 UNIQUE(event_id,user_id),
 FOREIGN KEY(event_id) REFERENCES library_events(id) ON DELETE CASCADE,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_event_registrations_event ON event_registrations(event_id,status);


-- Immutable payment and waiver ledger for library fines.
CREATE TABLE IF NOT EXISTS fine_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fine_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('payment', 'waiver')),
    amount REAL NOT NULL CHECK (amount >= 0),
    payment_method TEXT CHECK (payment_method IN ('cash', 'upi', 'card', 'online')),
    reference TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (fine_id) REFERENCES fines (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_fine_transactions_fine_created
ON fine_transactions (fine_id, created_at DESC);


-- Condition and disposition recorded when a library item is returned.
CREATE TABLE IF NOT EXISTS borrow_return_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    borrow_record_id INTEGER NOT NULL UNIQUE,
    book_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    condition TEXT NOT NULL CHECK (condition IN ('good', 'damaged', 'lost')),
    notes TEXT,
    inventory_action TEXT NOT NULL CHECK (inventory_action IN ('restocked', 'held_for_repair', 'written_off')),
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (borrow_record_id) REFERENCES borrow_records (id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_return_assessments_book
ON borrow_return_assessments (book_id, created_at DESC);


-- Inventory stock adjustment history
CREATE TABLE IF NOT EXISTS inventory_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    actor_user_id INTEGER,
    adjustment_type TEXT NOT NULL CHECK (adjustment_type IN ('restock', 'write_off', 'correction')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    previous_total INTEGER NOT NULL CHECK (previous_total >= 0),
    new_total INTEGER NOT NULL CHECK (new_total >= 0),
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_inventory_adjustments_book_created
ON inventory_adjustments (book_id, created_at DESC);
