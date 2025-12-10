from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from pymongo import MongoClient
from dotenv import load_dotenv
import os
from datetime import datetime
import re

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret')
bcrypt = Bcrypt(app)
CORS(app)

# MongoDB Connection
client = MongoClient(os.getenv('MONGODB_URI'))
db = client.petadoption
users_collection = db.users
pets_collection = db.pets

def calculate_match_score(quiz, pet):
    """Simple matching algorithm - no real AI needed"""
    score = 0
    
    # Activity match (30 points)
    activity_map = {'low': 1, 'medium': 2, 'high': 3}
    user_activity = activity_map.get(quiz.get('activity', 'medium'), 2)
    pet_activity = activity_map.get(pet.get('energy_level', 'medium'), 2)
    if user_activity == pet_activity:
        score += 30
    elif abs(user_activity - pet_activity) == 1:
        score += 15
    
    # Size match (25 points)
    if quiz.get('home_size') == pet.get('size'):
        score += 25
    
    # Pet count compatibility (20 points)
    if int(quiz.get('current_pets', 0)) < 2 or pet.get('size') == 'small':
        score += 20
    
    # Allergies (25 points)
    if not quiz.get('allergies') or pet.get('hypoallergenic', False):
        score += 25
    
    return min(score, 100)

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Get all available pets
    pets = list(pets_collection.find({'status': 'available'}).sort('created_at', -1).limit(12))
    
    return render_template('index.html', pets=pets)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        role = request.form.get('role', 'user')
        
        # Check if user exists
        if users_collection.find_one({'email': email}):
            flash('User already exists!', 'error')
            return render_template('register.html')
        
        # Hash password
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        
        user_id = users_collection.insert_one({
            'name': name,
            'email': email,
            'password': hashed_pw,
            'role': role,
            'created_at': datetime.utcnow()
        }).inserted_id
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        user = users_collection.find_one({'email': email})
        if user and bcrypt.check_password_hash(user['password'], password):
            session['user_id'] = str(user['_id'])
            session['user_name'] = user['name']
            session['user_role'] = user['role']
            flash('Login successful!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials!', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('login'))

@app.route('/pets')
def pet_list():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    breed_filter = request.args.get('breed', '')
    query = {'status': 'available'}
    if breed_filter:
        query['breed'] = {'$regex': breed_filter, '$options': 'i'}
    
    pets = list(pets_collection.find(query).sort('created_at', -1).limit(20))
    return render_template('pet_list.html', pets=pets, breed_filter=breed_filter)

@app.route('/add-pet', methods=['GET', 'POST'])
def add_pet():
    if 'user_id' not in session or session['user_role'] != 'shelter':
        flash('Shelters only!', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        pet_data = {
            'name': request.form['name'],
            'breed': request.form['breed'],
            'age': int(request.form['age']),
            'energy_level': request.form['energy_level'],
            'size': request.form['size'],
            'hypoallergenic': request.form.get('hypoallergenic') == 'on',
            'personality': request.form['personality'].split(','),
            'status': 'available',
            'shelter_id': session['user_id'],
            'created_at': datetime.utcnow()
        }
        
        pets_collection.insert_one(pet_data)
        flash('Pet added successfully!', 'success')
        return redirect(url_for('index'))
    
    return render_template('add_pet.html')

@app.route('/match-quiz', methods=['POST'])
def match_quiz():
    quiz_data = {
        'activity': request.form['activity'],
        'home_size': request.form['home_size'],
        'current_pets': request.form['current_pets'],
        'allergies': request.form.get('allergies') == 'on'
    }
    
    # Get all available pets
    pets = list(pets_collection.find({'status': 'available'}))
    
    # Calculate matches
    matches = []
    for pet in pets:
        pet_dict = dict(pet)
        score = calculate_match_score(quiz_data, pet_dict)
        matches.append({'pet': pet_dict, 'score': score})
    
    # Sort by score
    matches.sort(key=lambda x: x['score'], reverse=True)
    top_matches = matches[:5]
    
    return render_template('match_results.html', matches=top_matches)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
