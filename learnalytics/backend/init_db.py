"""Create the tables and, on an empty database, load fictional demonstration data.

Run:  python -m backend.init_db
"""
import json
import os
from pathlib import Path

from .app import create_app
from .db import db, one, run
from .grading import finalize
from werkzeug.security import generate_password_hash

COURSES = [
    ("CS201", "Data Structures", "Arrays, stacks, queues and trees.", "instructor@demo.edu"),
    ("CS301", "Database Systems", "Relational design and SQL.", "instructor@demo.edu"),
    ("CS101", "Python Programming", "Programming fundamentals.", "meera@demo.edu"),
]

MATERIALS = {
    ("CS201", "Stacks"): "A stack is Last In, First Out (LIFO). push adds to the top, pop removes from the top and peek reads the top. Each takes O(1) time. Stacks are used for function calls, undo and bracket matching.",
    ("CS201", "Queues"): "A queue is First In, First Out (FIFO). enqueue adds at the rear and dequeue removes from the front. A circular queue reuses freed array slots. Queues are used in scheduling and breadth-first search.",
    ("CS201", "Trees"): "A binary tree node has at most two children. In a binary search tree, smaller keys go left and larger keys go right, so an in-order traversal visits keys in sorted order.",
    ("CS301", "SQL"): "SELECT reads rows, WHERE filters rows, GROUP BY groups them and HAVING filters groups. JOIN combines rows from related tables.",
    ("CS301", "Normalization"): "1NF requires atomic values. 2NF removes partial dependencies on part of a key. 3NF removes transitive dependencies between non-key columns.",
    ("CS101", "Functions"): "A Python function is defined with def. return sends a value back. A function without return gives None.",
}

# course, topic, difficulty, question, options (first one is correct), explanation
QUESTIONS = [
    ("CS201", "Stacks", "easy", "Which order does a stack follow?", ["Last in, first out", "First in, first out", "Sorted order", "Random order"], "The newest item is removed first."),
    ("CS201", "Stacks", "easy", "Which operation removes the top item of a stack?", ["pop", "push", "peek", "enqueue"], "pop removes and returns the top."),
    ("CS201", "Queues", "easy", "Which order does a queue follow?", ["First in, first out", "Last in, first out", "Priority only", "Reverse order"], "The oldest item leaves first."),
    ("CS201", "Queues", "medium", "Which traversal of a graph normally uses a queue?", ["Breadth-first search", "Depth-first search", "Binary search", "Heap sort"], "BFS visits level by level."),
    ("CS201", "Trees", "medium", "Which traversal of a binary search tree gives sorted keys?", ["In-order", "Pre-order", "Post-order", "Level-order"], "Left, node, right."),
    ("CS201", "Trees", "easy", "How many children can a binary tree node have at most?", ["Two", "One", "Three", "Any number"], "Binary means at most two."),
    ("CS301", "SQL", "easy", "Which clause filters rows before grouping?", ["WHERE", "HAVING", "ORDER BY", "LIMIT"], "HAVING filters groups instead."),
    ("CS301", "SQL", "medium", "Which join keeps every row of the left table?", ["LEFT JOIN", "INNER JOIN", "CROSS JOIN", "RIGHT JOIN"], "Unmatched rows get NULLs."),
    ("CS301", "Normalization", "medium", "Which normal form removes transitive dependencies?", ["3NF", "1NF", "2NF", "No normal form"], "That is the rule added by 3NF."),
    ("CS301", "Normalization", "easy", "What does 1NF require?", ["Atomic column values", "No foreign keys", "Exactly one table", "No primary key"], "Each cell holds one value."),
    ("CS101", "Functions", "easy", "Which keyword defines a function in Python?", ["def", "func", "function", "lambda only"], "def starts a function."),
    ("CS101", "Functions", "medium", "What does a function without return give back?", ["None", "0", "An empty string", "An error"], "Python returns None."),
]

STUDENTS = [("Aarav Demo", "student@demo.edu", "DEMO001"), ("Diya Demo", "diya@demo.edu", "DEMO002"),
            ("Kabir Demo", "kabir@demo.edu", "DEMO003"), ("Isha Demo", "isha@demo.edu", "DEMO004"),
            ("Rohan Demo", "rohan@demo.edu", "DEMO005")]


def seed():
    password = generate_password_hash(os.environ.get("SEED_PASSWORD") or "Demo@1234")
    users = {}
    people = [("Demo Admin", "admin@demo.edu", "", "admin"),
              ("Priya Sharma", "instructor@demo.edu", "", "instructor"),
              ("Meera Nair", "meera@demo.edu", "", "instructor")]
    people += [(n, e, r, "student") for n, e, r in STUDENTS]
    for name, email, roll, role in people:
        users[email] = one("INSERT INTO users (name,email,roll_no,role,password_hash) VALUES (%s,%s,%s,%s,%s) "
                           "RETURNING id", name, email, roll, role, password)["id"]
    courses = {}
    for code, title, description, teacher in COURSES:
        courses[code] = one("INSERT INTO courses (code,title,description,instructor_id) VALUES (%s,%s,%s,%s) "
                            "RETURNING id", code, title, description, users[teacher])["id"]
        # Aarav takes CS201 and CS301 only, to demonstrate course access control.
        for i, (_, email, _) in enumerate(STUDENTS):
            if not (code == "CS101" and i < 2):
                run("INSERT INTO enrollments VALUES (%s,%s)", courses[code], users[email])
    for (code, topic), content in MATERIALS.items():
        run("INSERT INTO materials (course_id,title,topic,content) VALUES (%s,%s,%s,%s)",
            courses[code], f"{topic}: revision notes", topic, content)
    questions = {code: [] for code in courses}
    for n, (code, topic, difficulty, body, options, why) in enumerate(QUESTIONS):
        correct = n % 4  # rotate so the answer is not always the first option
        others = options[1:]
        options = others[:correct] + [options[0]] + others[correct:]
        qid = one("INSERT INTO questions (course_id,topic,difficulty,body,options,correct_index,explanation,status) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,'approved') RETURNING id",
                  courses[code], topic, difficulty, body, json.dumps(options), correct, why)["id"]
        questions[code].append((qid, topic, correct))

    def assessment(code, title, minutes, released, auto=False, published=True):
        aid = one("INSERT INTO assessments (course_id,title,duration_minutes,passing_percent,published,released,auto_release) "
                  "VALUES (%s,%s,%s,50,%s,%s,%s) RETURNING id",
                  courses[code], title, minutes, published, released, auto)["id"]
        for pos, (qid, _, _) in enumerate(questions[code]):
            run("INSERT INTO assessment_questions VALUES (%s,%s,%s)", aid, qid, pos)
        return aid

    def complete(aid, code, email, wrong_topics, miss_every):
        attempt = one("INSERT INTO attempts (assessment_id,student_id,deadline) "
                      "VALUES (%s,%s,now() + interval '10 minutes') RETURNING id", aid, users[email])["id"]
        for n, (qid, topic, correct) in enumerate(questions[code]):
            wrong = topic in wrong_topics or (miss_every and n % miss_every == miss_every - 1)
            run("INSERT INTO attempt_answers VALUES (%s,%s,%s)", attempt, qid, (correct + 1) % 4 if wrong else correct)
        finalize(attempt)

    mid = assessment("CS201", "Data Structures: Midterm", 15, released=True)
    for i, (_, email, _) in enumerate(STUDENTS):
        complete(mid, "CS201", email, {"Trees"} if i == 0 else set(), [0, 2, 3, 0, 4][i])
    db_quiz = assessment("CS301", "SQL and Normalization Quiz", 10, released=True)
    for i, (_, email, _) in enumerate(STUDENTS[:4]):
        complete(db_quiz, "CS301", email, {"Normalization"} if i in (0, 2) else set(), [0, 3, 0, 2][i])
    assessment("CS201", "Practice Test (instant results)", 5, released=False, auto=True)
    assessment("CS301", "Unit Test (instructor releases results)", 10, released=False)
    assessment("CS101", "Functions Check (draft)", 5, released=False, published=False)


def main():
    app = create_app()
    with app.app_context():
        db().execute((Path(__file__).parent / "schema.sql").read_text())
        db().execute("LOCK TABLE users IN EXCLUSIVE MODE")
        if not one("SELECT 1 AS ok FROM users LIMIT 1"):
            seed()
            print("Demonstration data loaded.")
        db().commit()
        print("Database ready.")


if __name__ == "__main__":
    main()
