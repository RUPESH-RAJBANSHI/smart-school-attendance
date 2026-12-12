
from database.connection import engine, Base
from database.models import Attendance, Student

def initialize_database():
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully!")
    print("Students and attendance tables created successfully!")

if __name__ == "__main__":
    initialize_database()
