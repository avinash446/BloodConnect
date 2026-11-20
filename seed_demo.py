"""Optional: fill the database with demo data so every screen has something to show.
Run after `python database.py`:   python seed_demo.py
All demo accounts use the password  Demo@1234
"""
import random
from datetime import date, datetime, timedelta

import config
from database import query, create_user, init_db

PW = "Demo@1234"
random.seed(7)

if query("SELECT 1 FROM users WHERE email='donor1@demo.in'", one=True):
    raise SystemExit("Demo data already exists.")

if not query("SELECT 1 FROM users WHERE role='admin'", one=True):
    create_user("admin", "Administrator", "admin@demo.in", "9000000000", PW, "Bengaluru")

names = ["Aarav Gowda", "Priya Nair", "Rahul Shetty", "Sneha Patil", "Kiran Kumar", "Divya Rao", "Manoj Reddy",
         "Anjali Hegde", "Vikram Singh", "Meghana S", "Harish B", "Pooja Iyer", "Suresh Naik", "Nisha Menon",
         "Arjun Prasad", "Lakshmi Devi"]
areas = ["Kuvempunagar", "Vijayanagar", "Jayanagar", "Whitefield", "Hebbal", "Banashankari", "Indiranagar", "Gokulam"]
cities = ["Bengaluru", "Bengaluru", "Bengaluru", "Mysuru"]
for i, n in enumerate(names, 1):
    city = random.choice(cities)
    uid = create_user("donor", n, f"donor{i}@demo.in", f"98450{10000 + i * 37}", PW, city)
    last = date.today() - timedelta(days=random.choice([20, 45, 100, 200, 400])) if i % 4 else None
    query("INSERT INTO donor_profiles (user_id, age, gender, blood_group, area, availability, last_donation) "
          "VALUES (%s,%s,%s,%s,%s,%s,%s)",
          (uid, random.randint(19, 52), random.choice(["Male", "Female"]), config.BLOOD_GROUPS[(i * 3) % 8],
           random.choice(areas), 0 if i == 5 else 1, last), commit=True)

hospitals = [("Sri Jayadeva Blood Centre", "Blood Bank", "KA-BB-1042", "Bannerghatta Road", "Bengaluru", "active"),
             ("Cauvery Multispeciality Hospital", "Hospital", "KA-H-2210", "Vijayanagar 2nd Stage", "Mysuru", "active"),
             ("Lifeline Voluntary Blood Bank", "Blood Bank", "KA-BB-3381", "Indiranagar 100ft Road", "Bengaluru", "active"),
             ("Sunrise Care Hospital", "Hospital", "KA-H-9902", "Hebbal Main Road", "Bengaluru", "pending")]
for i, (org, typ, lic, addr, city, status) in enumerate(hospitals, 1):
    uid = create_user("hospital", ["Anil Kumar","Rekha Joshi","Sameer Ali","Latha Murthy"][i-1], f"hospital{i}@demo.in", f"80880{20000 + i * 91}", PW, city, status)
    query("INSERT INTO hospital_profiles (user_id, org_name, org_type, license_no, address) VALUES (%s,%s,%s,%s,%s)",
          (uid, org, typ, lic, addr), commit=True)
    if status == "active":
        for g in config.BLOOD_GROUPS:
            query("INSERT INTO blood_stock (hospital_id, blood_group, units, updated_at) VALUES (%s,%s,%s,%s)",
                  (uid, g, random.choice([0, 2, 3, 6, 9, 14, 20]), datetime.now()), commit=True)

rq = create_user("requester", "Ramesh Kulkarni", "requester1@demo.in", "9741100110", PW, "Bengaluru")
rq2 = create_user("requester", "Fatima Khan", "requester2@demo.in", "9741100220", PW, "Mysuru")
samples = [(rq, "Savitha Kulkarni", "B+", 2, "Manipal Hospital, Old Airport Rd", "Bengaluru", 1, "Critical", "Surgery scheduled, ICU ward 3"),
           (rq, "Baby of Ramesh", "O-", 1, "Cloudnine Hospital", "Bengaluru", 3, "Urgent", ""),
           (rq2, "Abdul Khan", "A+", 3, "Cauvery Multispeciality Hospital", "Mysuru", 5, "Normal", "Dialysis patient"),
           (rq2, "Geeta Bai", "AB+", 1, "KR Hospital", "Mysuru", 2, "Urgent", "")]
for u, pat, g, units, hosp, city, days, urg, note in samples:
    query("INSERT INTO blood_requests (requester_id, patient_name, blood_group, units_required, hospital_name, city, "
          "contact_phone, needed_by, urgency, note, status, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Pending',%s)",
          (u, pat, g, units, hosp, city, "9741100110", date.today() + timedelta(days=days), urg, note or None,
           datetime.now() - timedelta(hours=days * 3)), commit=True)
print("Demo data created. Log in with any demo email (donor1@demo.in, requester1@demo.in, hospital1@demo.in, "
      "admin@demo.in) and password", PW)
