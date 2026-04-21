from sqlalchemy import create_engine, text
engine = create_engine("mysql+pymysql://root:Ashok%20%4015121@localhost:3306/service_desk_db")
with engine.connect() as conn:
    for row in conn.execute(text("SELECT * FROM users LIMIT 20")):
        print(row)
