import os, random, smtplib, bcrypt, streamlit as st
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.getenv('DATABASE_URL'))

# ---------- helpers ----------
def hash_pw(p):
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()

def verify_pw(p, h):
    return bcrypt.checkpw(p.encode(), h.encode())


def gen_otp():
    return str(random.randint(100000, 999999))


def send_email(to_email, subject, body):
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = os.getenv('EMAIL_USER')
    msg['To'] = to_email
    server = smtplib.SMTP(os.getenv('SMTP_SERVER'), int(os.getenv('SMTP_PORT')))
    server.starttls()
    server.login(os.getenv('EMAIL_USER'), os.getenv('EMAIL_PASS'))
    server.send_message(msg)
    server.quit()

# ---------- auth ----------
def signup(name, email, password):
    otp = gen_otp()
    expiry = datetime.now() + timedelta(minutes=10)
    with engine.begin() as con:
        con.execute(text('''INSERT INTO users(name,email,password_hash,is_verified,otp_code,otp_expiry)
        VALUES(:n,:e,:p,0,:o,:x)'''), {
            'n': name, 'e': email, 'p': hash_pw(password), 'o': otp, 'x': expiry
        })
    send_email(email, 'Verify Account', f'Your OTP is {otp}')


def verify_account(email, otp):
    with engine.begin() as con:
        row = con.execute(text('SELECT otp_code, otp_expiry FROM users WHERE email=:e'), {'e': email}).fetchone()
        if not row:
            return False
        if row[0] == otp and datetime.now() <= row[1]:
            con.execute(text('UPDATE users SET is_verified=1 WHERE email=:e'), {'e': email})
            return True
    return False


def login(email, password):
    with engine.begin() as con:
        row = con.execute(text('SELECT password_hash,is_verified FROM users WHERE email=:e'), {'e': email}).fetchone()
        if row and row[1] and verify_pw(password, row[0]):
            return True
    return False


def forgot_password(email):
    otp = gen_otp()
    expiry = datetime.now() + timedelta(minutes=10)
    with engine.begin() as con:
        con.execute(text('UPDATE users SET otp_code=:o, otp_expiry=:x WHERE email=:e'), {'o': otp, 'x': expiry, 'e': email})
    send_email(email, 'Reset Password OTP', f'Your OTP is {otp}')


def reset_password(email, otp, new_password):
    with engine.begin() as con:
        row = con.execute(text('SELECT otp_code, otp_expiry FROM users WHERE email=:e'), {'e': email}).fetchone()
        if row and row[0] == otp and datetime.now() <= row[1]:
            con.execute(text('UPDATE users SET password_hash=:p WHERE email=:e'), {'p': hash_pw(new_password), 'e': email})
            return True
    return False

# ---------- UI ----------
st.title('Authentication System')
menu = st.sidebar.selectbox('Menu', ['Login','Signup','Verify OTP','Forgot Password','Reset Password'])

if menu == 'Signup':
    n = st.text_input('Name')
    e = st.text_input('Email')
    p = st.text_input('Password', type='password')
    if st.button('Create Account'):
        signup(n,e,p)
        st.success('OTP sent to email')

elif menu == 'Verify OTP':
    e = st.text_input('Email')
    o = st.text_input('OTP')
    if st.button('Verify'):
        st.success('Verified') if verify_account(e,o) else st.error('Invalid OTP')

elif menu == 'Login':
    e = st.text_input('Email')
    p = st.text_input('Password', type='password')
    if st.button('Login'):
        if login(e,p):
            st.success('Login Success')
            st.session_state['user'] = e
        else:
            st.error('Invalid login or not verified')

elif menu == 'Forgot Password':
    e = st.text_input('Email')
    if st.button('Send OTP'):
        forgot_password(e)
        st.success('Reset OTP sent')

elif menu == 'Reset Password':
    e = st.text_input('Email')
    o = st.text_input('OTP')
    p = st.text_input('New Password', type='password')
    if st.button('Reset'):
        st.success('Password changed') if reset_password(e,o,p) else st.error('Invalid OTP')