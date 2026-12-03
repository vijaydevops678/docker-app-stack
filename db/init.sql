-- Runs once, when the PostgreSQL volume is created for the first time.
-- To run it again: make clean && make up   (this DELETES all data)

CREATE TABLE IF NOT EXISTS tasks (
    id          BIGSERIAL    PRIMARY KEY,
    title       VARCHAR(200) NOT NULL CHECK (length(trim(title)) > 0),
    done        BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done);

INSERT INTO tasks (title) VALUES
    ('Write a multi-stage Dockerfile'),
    ('Run every container as a non-root user'),
    ('Scan the image with Trivy');
