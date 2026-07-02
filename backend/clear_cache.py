import sqlite3

def clear_bad_data():
    conn = sqlite3.connect('recollect.db')
    cursor = conn.cursor()
    # Delete entries that were saved as the neutral fallback
    cursor.execute("DELETE FROM echos WHERE v = 0.5 AND e = 0.5")
    print(f"Cleared {cursor.rowcount} bad cache entries.")
    conn.commit()
    conn.close()

clear_bad_data()