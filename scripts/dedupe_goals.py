import sqlite3
import os
import sys

# Append the project root to sys.path if needed
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

POSSIBLE_DB_PATHS = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app', 'db', 'memories.db'),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'mentor.db'),
    os.path.join(os.getcwd(), 'app', 'db', 'memories.db')
]

DB_PATH = next((p for p in POSSIBLE_DB_PATHS if os.path.exists(p)), POSSIBLE_DB_PATHS[0])

def deduplicate_goals():
    if not os.path.exists(DB_PATH):
        print(f'Database not found at {DB_PATH}')
        return

    with sqlite3.connect(DB_PATH) as conn:
        print('Connected to database.')
        # Find duplicates keeping the lowest ID
        cursor = conn.execute('''
            SELECT user_id, LOWER(TRIM(title)) as norm_title, MIN(id) as keep_id, COUNT(*) as cnt
            FROM user_goals
            GROUP BY user_id, norm_title
            HAVING cnt > 1
        ''')
        duplicates = cursor.fetchall()
        
        if not duplicates:
            print('No duplicate goals found.')
            return
            
        deleted_count = 0
        for user_id, norm_title, keep_id, cnt in duplicates:
            print(f'Found {cnt} copies of goal "{norm_title}" for user {user_id}. Keeping ID {keep_id}.')
            conn.execute('''
                DELETE FROM user_goals 
                WHERE user_id = ? 
                AND LOWER(TRIM(title)) = ? 
                AND id != ?
            ''', (user_id, norm_title, keep_id))
            deleted_count += (cnt - 1)
            
        conn.commit()
        print(f'Successfully deleted {deleted_count} duplicate goals.')

if __name__ == '__main__':
    deduplicate_goals()
