import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

cursor.execute("""
UPDATE users
SET role = 'organizer'
WHERE email = 'organizer@gmail.com'
""")

conn.commit()
conn.close()

print("✅ Organizer role assigned successfully")