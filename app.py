from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, time
import json
import random
import os
from io import BytesIO
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
import secrets
from functools import wraps
from markupsafe import Markup

app = Flask(__name__)
app.config['SECRET_KEY'] = 'theater-booking-system-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///theater.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# ========== DATABASE MODELS ==========
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

class Movie(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    duration = db.Column(db.String(20), nullable=False)
    genre = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.String(10), nullable=False)
    language = db.Column(db.String(50), nullable=False)
    director = db.Column(db.String(100), nullable=False)
    cast = db.Column(db.Text, nullable=False)
    trailer_url = db.Column(db.String(500))
    release_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    poster_prefix = db.Column(db.String(10), nullable=False)
    theme_images = db.Column(db.Text)

class Show(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    movie_id = db.Column(db.Integer, db.ForeignKey('movie.id'), nullable=False)
    show_date = db.Column(db.Date, nullable=False)
    show_time = db.Column(db.Time, nullable=False)
    theater = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    total_seats = db.Column(db.Integer, default=60)
    available_seats = db.Column(db.Integer, default=60)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    movie = db.relationship('Movie', backref='shows')

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    show_id = db.Column(db.Integer, db.ForeignKey('show.id'), nullable=False)
    seats = db.Column(db.Text, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    booking_date = db.Column(db.DateTime, default=db.func.current_timestamp())
    status = db.Column(db.String(20), default='confirmed')
    user = db.relationship('User', backref='bookings')
    show = db.relationship('Show', backref='bookings')

class Seat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    show_id = db.Column(db.Integer, db.ForeignKey('show.id'), nullable=False)
    seat_number = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(20), default='available')
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=True)
    show = db.relationship('Show', backref='seat_list')

# ========== DECORATORS ==========
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first!', 'danger')
            return redirect(url_for('user_login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first!', 'danger')
            return redirect(url_for('admin_login'))
        user = User.query.get(session['user_id'])
        if not user or not user.is_admin:
            flash('Admin access required!', 'danger')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# ========== HELPER FUNCTIONS ==========
def generate_booking_id():
    return 'BK' + datetime.now().strftime('%Y%m%d') + str(secrets.randbelow(10000)).zfill(4)

def get_random_welcome_image():
    images = ['wc_1.jpg', 'wc_2.jpg', 'wc_3.jpg']
    return random.choice(images)

def initialize_seats_for_show(show_id):
    """Create 60 seats (A1 to F10) for a show"""
    rows = ['A', 'B', 'C', 'D', 'E', 'F']
    seats = []
    for row in rows:
        for number in range(1, 11):
            seat = Seat(
                show_id=show_id,
                seat_number=f"{row}{number}",
                status='available'
            )
            seats.append(seat)
    try:
        db.session.add_all(seats)
        db.session.commit()
        return True
    except Exception as e:
        db.session.rollback()
        print(f"Error creating seats for show {show_id}: {e}")
        return False

def get_seat_section(seat_number):
    """Determine seat section based on row"""
    row = seat_number[0].upper()
    if row in ['A', 'B']:
        return 'front'
    elif row in ['C', 'D']:
        return 'middle'
    else:  # E, F
        return 'back'

def create_default_admin():
    """Create default admin if it doesn't exist"""
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        print("Creating default admin user...")
        admin_user = User(
            username='admin',
            email='admin@usptheaters.com',
            password=generate_password_hash('admin123'),
            is_admin=True
        )
        try:
            db.session.add(admin_user)
            db.session.commit()
            print("Default admin created: admin/admin123")
            return admin_user
        except Exception as e:
            db.session.rollback()
            print(f"Error creating admin: {e}")
            return None
    return admin

def create_shows_for_january_2026():
    """Create shows from January 15th to 25th, 2026"""
    print("\n" + "="*60)
    print("CREATING SHOWS FOR JANUARY 15-25, 2026")
    print("="*60)
    
    # Get all movies
    movies = Movie.query.all()
    if not movies:
        print("ERROR: No movies found in database!")
        return 0
    
    print(f"Found {len(movies)} movies in database")
    
    # Clear existing shows first
    try:
        print("Clearing existing shows...")
        # Delete in correct order due to foreign key constraints
        Seat.query.delete()
        Booking.query.delete()
        Show.query.delete()
        db.session.commit()
        print("✓ Cleared existing data")
    except Exception as e:
        db.session.rollback()
        print(f"✗ Error clearing existing data: {e}")
        return 0
    
    # Define show times
    show_times = [
        time(10, 0),   # 10:00 AM
        time(14, 0),   # 2:00 PM
        time(18, 0),   # 6:00 PM
        time(21, 30)   # 9:30 PM
    ]
    
    # Define theaters
    theaters = ["USP Theater 1", "USP Theater 2", "USP Theater 3", "USP Theater 4"]
    
    shows_created = 0
    
    # Create shows for each day from Jan 15 to Jan 25, 2026
    for day in range(15, 26):  # 15 to 25 inclusive
        show_date = datetime(2026, 1, day).date()
        print(f"\n📅 Creating shows for {show_date.strftime('%d %b, %Y')}")
        
        for movie in movies:
            print(f"  🎬 Movie: {movie.title}")
            
            # Create 2 shows for each movie each day
            for show_num in range(2):
                # Randomly select show time and theater
                show_time = random.choice(show_times)
                theater = random.choice(theaters)
                
                # Calculate price
                price = 300.0  # Base price
                if show_time.hour < 12:  # Morning show
                    price = price * 0.8
                elif show_time.hour >= 21:  # Night show
                    price = price * 1.2
                
                price = round(price, 2)
                
                # Create the show
                show = Show(
                    movie_id=movie.id,
                    show_date=show_date,
                    show_time=show_time,
                    theater=theater,
                    price=price,
                    total_seats=60,
                    available_seats=60
                )
                
                try:
                    db.session.add(show)
                    db.session.flush()  # Get the ID without committing
                    
                    # Create seats for this show
                    if initialize_seats_for_show(show.id):
                        shows_created += 1
                        print(f"    ✓ Show {show_num+1}: {show_time.strftime('%I:%M %p')} in {theater} - ₹{price}")
                    else:
                        print(f"    ✗ Failed to create seats for show")
                        
                except Exception as e:
                    print(f"    ✗ Error creating show: {e}")
    
    try:
        db.session.commit()
        print(f"\n✅ SUCCESS: Created {shows_created} shows for January 15-25, 2026")
        print("="*60)
        return shows_created
    except Exception as e:
        db.session.rollback()
        print(f"💥 ERROR committing shows: {e}")
        print("="*60)
        return 0

# ========== CONTEXT PROCESSOR ==========
@app.context_processor
def inject_datetime():
    """Make datetime module available to all templates"""
    return dict(datetime=datetime)

# ========== ROUTES ==========
# Updated index route for Vercel
@app.route('/')
def index():
    """Main index route - serves the home page"""
    return redirect(url_for('home'))

@app.route('/home')
def home():
    welcome_image = get_random_welcome_image()
    movies = Movie.query.all()
    for movie in movies:
        if movie.theme_images:
            try:
                images = json.loads(movie.theme_images)
                movie.random_image = random.choice(images)
            except:
                movie.random_image = f"{movie.poster_prefix}_1.jpg"
        else:
            movie.random_image = f"{movie.poster_prefix}_1.jpg"
    
    return render_template('welcome.html', welcome_image=welcome_image, movies=movies)

@app.route('/movies')
def movies():
    all_movies = Movie.query.all()
    for movie in all_movies:
        if movie.theme_images:
            try:
                images = json.loads(movie.theme_images)
                movie.random_image = random.choice(images)
            except:
                movie.random_image = f"{movie.poster_prefix}_1.jpg"
        else:
            movie.random_image = f"{movie.poster_prefix}_1.jpg"
    return render_template('movies.html', movies=all_movies)

@app.route('/movie/<int:movie_id>')
def movie_detail(movie_id):
    movie = Movie.query.get_or_404(movie_id)
    
    # Get ALL shows for this movie
    shows = Show.query.filter_by(movie_id=movie_id)\
                     .order_by(Show.show_date, Show.show_time)\
                     .all()
    
    print(f"\nDEBUG: Movie '{movie.title}' - {len(shows)} shows found")
    
    # Get theme images
    theme_images = []
    if movie.theme_images:
        try:
            theme_images = json.loads(movie.theme_images)
        except:
            theme_images = []
    
    return render_template('movie_detail.html', movie=movie, shows=shows, theme_images=theme_images)

@app.route('/shows/<int:show_id>/seats', methods=['GET', 'POST'])
@login_required
def seat_selection(show_id):
    show = Show.query.get_or_404(show_id)
    movie = Movie.query.get(show.movie_id)
    
    # Check if seats exist for this show
    seat_count = Seat.query.filter_by(show_id=show_id).count()
    if seat_count == 0:
        initialize_seats_for_show(show_id)
    
    if request.method == 'POST':
        selected_seats = request.form.getlist('seats')
        if not selected_seats:
            flash('Please select at least one seat!', 'danger')
            return redirect(url_for('seat_selection', show_id=show_id))

        # Check seat availability
        for seat_num in selected_seats:
            seat = Seat.query.filter_by(show_id=show_id, seat_number=seat_num).first()
            if not seat or seat.status != 'available':
                flash(f'Seat {seat_num} is no longer available!', 'danger')
                return redirect(url_for('seat_selection', show_id=show_id))

        # Calculate total
        total = 0
        base_price = show.price
        for seat_num in selected_seats:
            section = get_seat_section(seat_num)
            if section == 'front':
                total += base_price * 1.2
            elif section == 'back':
                total += base_price * 0.8
            else:
                total += base_price
        
        total = total * 1.18 + 20  # 18% tax + ₹20 fee
        total = round(total, 2)

        session['selected_seats'] = selected_seats
        session['show_id'] = show_id
        session['booking_total'] = total

        return redirect(url_for('confirm_booking'))
    
    # Get all seats for this show
    seats = Seat.query.filter_by(show_id=show_id).order_by(Seat.seat_number).all()
    
    # Organize seats by row
    seat_matrix = {row: [] for row in ['A', 'B', 'C', 'D', 'E', 'F']}
    for seat in seats:
        row = seat.seat_number[0].upper()
        if row in seat_matrix:
            seat_matrix[row].append(seat)
    
    # Sort seats within each row
    for row in seat_matrix:
        seat_matrix[row].sort(key=lambda x: int(x.seat_number[1:]) if x.seat_number[1:].isdigit() else 0)
    
    return render_template('seat.html', 
                         show=show, 
                         movie=movie, 
                         seat_matrix=seat_matrix,
                         get_seat_section=get_seat_section)

# ========== ADD THIS ROUTE ==========
@app.route('/admin/show/<int:show_id>/seats')
@admin_required
def view_show_seats(show_id):
    """Admin view of all seats for a show"""
    show = Show.query.get_or_404(show_id)
    movie = Movie.query.get(show.movie_id)
    
    # Get all seats for this show
    seats = Seat.query.filter_by(show_id=show_id).order_by(Seat.seat_number).all()
    
    # Organize seats by row
    seat_matrix = {row: [] for row in ['A', 'B', 'C', 'D', 'E', 'F']}
    for seat in seats:
        row = seat.seat_number[0].upper()
        if row in seat_matrix:
            seat_matrix[row].append(seat)
    
    # Sort seats within each row
    for row in seat_matrix:
        seat_matrix[row].sort(key=lambda x: int(x.seat_number[1:]) if x.seat_number[1:].isdigit() else 0)
    
    # Count seat statuses
    available_count = Seat.query.filter_by(show_id=show_id, status='available').count()
    booked_count = Seat.query.filter_by(show_id=show_id, status='booked').count()
    
    return render_template('view_show_seats.html', 
                         show=show, 
                         movie=movie, 
                         seat_matrix=seat_matrix,
                         available_count=available_count,
                         booked_count=booked_count,
                         get_seat_section=get_seat_section)

@app.route('/confirm-booking', methods=['GET', 'POST'])
@login_required
def confirm_booking():
    if 'selected_seats' not in session or 'show_id' not in session:
        flash('No seats selected!', 'danger')
        return redirect(url_for('movies'))
    
    show = Show.query.get(session['show_id'])
    movie = Movie.query.get(show.movie_id)
    selected_seats = session['selected_seats']
    total = session['booking_total']
    
    if request.method == 'POST':
        # Create booking
        booking = Booking(
            booking_id=generate_booking_id(),
            user_id=session['user_id'],
            show_id=show.id,
            seats=json.dumps(selected_seats),
            total_amount=total,
            status='confirmed'
        )
        db.session.add(booking)
        db.session.commit()
        
        # Update seat status
        for seat_num in selected_seats:
            seat = Seat.query.filter_by(show_id=show.id, seat_number=seat_num).first()
            if seat:
                seat.status = 'booked'
                seat.booking_id = booking.id
        
        # Update available seats
        show.available_seats -= len(selected_seats)
        db.session.commit()
        
        # Clear session
        session.pop('selected_seats', None)
        session.pop('show_id', None)
        session.pop('booking_total', None)
        
        flash(f'Booking successful! Your booking ID: {booking.booking_id}', 'success')
        return redirect(url_for('view_ticket', booking_id=booking.booking_id))
    
    return render_template('confirm_booking.html', show=show, movie=movie, seats=selected_seats, total=total)

@app.route('/ticket/<booking_id>')
@login_required
def view_ticket(booking_id):
    booking = Booking.query.filter_by(booking_id=booking_id).first_or_404()
    
    if booking.user_id != session['user_id'] and not User.query.get(session['user_id']).is_admin:
        flash('Access denied!', 'danger')
        return redirect(url_for('home'))
    
    show = booking.show
    movie = Movie.query.get(show.movie_id)
    seats = json.loads(booking.seats)
    
    return render_template('ticket.html', booking=booking, show=show, movie=movie, seats=seats)

@app.route('/download-ticket/<booking_id>')
@login_required
def download_ticket(booking_id):
    booking = Booking.query.filter_by(booking_id=booking_id).first_or_404()
    
    if booking.user_id != session['user_id']:
        flash('Access denied!', 'danger')
        return redirect(url_for('home'))
    
    show = booking.show
    movie = Movie.query.get(show.movie_id)
    seats = json.loads(booking.seats)
    
    # Create PDF
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    p.setFont("Helvetica-Bold", 24)
    p.drawCentredString(width/2, height-50, "USP THEATERS")
    
    p.setFont("Helvetica-Bold", 18)
    p.drawCentredString(width/2, height-100, movie.title)
    
    p.setFont("Helvetica", 12)
    y = height-150
    details = [
        f"Booking ID: {booking.booking_id}",
        f"Date: {booking.booking_date.strftime('%d-%m-%Y %I:%M %p')}",
        f"Movie: {movie.title}",
        f"Show Date: {show.show_date.strftime('%d-%m-%d')}",
        f"Show Time: {show.show_time.strftime('%I:%M %p')}",
        f"Theater: {show.theater}",
        f"Seats: {', '.join(seats)}",
        f"Total Amount: ₹{booking.total_amount:.2f}",
        f"Status: {booking.status.title()}",
        f"Duration: {movie.duration}",
        f"Language: {movie.language}"
    ]
    
    for detail in details:
        p.drawString(100, y, detail)
        y -= 30
    
    p.setFont("Helvetica-Oblique", 10)
    p.drawCentredString(width/2, 50, "Thank you for booking with USP Theaters!")
    p.drawCentredString(width/2, 30, "Please arrive 15 minutes before showtime")
    
    p.showPage()
    p.save()
    buffer.seek(0)
    
    return send_file(buffer, as_attachment=True, download_name=f'ticket_{booking.booking_id}.pdf', mimetype='application/pdf')

# ========== USER BOOKINGS ROUTES ==========
@app.route('/my-bookings')
@login_required
def my_bookings():
    user_id = session['user_id']
    bookings = Booking.query.filter_by(user_id=user_id)\
                           .order_by(Booking.booking_date.desc())\
                           .all()
    
    for booking in bookings:
        booking.show_detail = Show.query.get(booking.show_id)
        if booking.show_detail:
            booking.movie_detail = Movie.query.get(booking.show_detail.movie_id)
        else:
            booking.movie_detail = None
        
        try:
            booking.seats_list = json.loads(booking.seats) if booking.seats else []
        except:
            booking.seats_list = []
    
    return render_template('my_bookings.html', bookings=bookings)

@app.route('/cancel-booking/<booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    """User cancel booking with 80% refund - IMPROVED WITH DETAILED MESSAGES"""
    print(f"DEBUG: Cancel booking called for booking_id: {booking_id}")
    
    try:
        booking = Booking.query.filter_by(booking_id=booking_id).first_or_404()
        print(f"DEBUG: Booking found: {booking.booking_id}, status: {booking.status}")
        
        if booking.user_id != session['user_id']:
            print("DEBUG: User ID mismatch!")
            flash('⚠️ Access denied! You can only cancel your own bookings.', 'danger')
            return redirect(url_for('my_bookings'))
        
        # Check if already cancelled
        if booking.status == 'cancelled':
            flash('ℹ️ Booking is already cancelled! No action taken.', 'info')
            return redirect(url_for('my_bookings'))
        
        # Get show details
        show = Show.query.get(booking.show_id)
        if not show:
            flash('❌ Show not found! Cannot process cancellation.', 'danger')
            return redirect(url_for('my_bookings'))
        
        movie = Movie.query.get(show.movie_id)
        movie_title = movie.title if movie else "Unknown Movie"
        
        print(f"DEBUG: Show found - Date: {show.show_date}, Time: {show.show_time}")
        
        # Calculate refund details
        refund_percentage = 80  # 80% refund policy
        refund_amount = round(booking.total_amount * (refund_percentage / 100), 2)
        cancellation_fee = round(booking.total_amount * 0.2, 2)  # 20% fee
        
        # Parse seats
        seats_list = []
        if booking.seats:
            try:
                seats_list = json.loads(booking.seats)
            except:
                if isinstance(booking.seats, str):
                    seats_list = [s.strip() for s in booking.seats.split(',')]
                else:
                    seats_list = []
        
        seats_count = len(seats_list)
        seats_str = ", ".join(seats_list) if seats_list else "Not specified"
        
        # Get show datetime for display
        show_datetime = datetime.combine(show.show_date, show.show_time)
        show_datetime_str = show_datetime.strftime('%d %b, %Y at %I:%M %p')
        
        # Check if show has already happened
        current_time = datetime.now()
        if show_datetime < current_time:
            flash(f'❌ Cannot cancel booking! The show "{movie_title}" already happened on {show_datetime_str}.', 'danger')
            return redirect(url_for('my_bookings'))
        
        # Calculate time until show for reference
        time_until_show = show_datetime - current_time
        hours_until_show = time_until_show.total_seconds() / 3600
        
        print(f"DEBUG: Seats to free: {seats_list}")
        
        # Update booking status
        booking.status = 'cancelled'
        
        # Mark seats as available
        seats_freed = 0
        for seat_number in seats_list:
            seat = Seat.query.filter_by(show_id=booking.show_id, seat_number=str(seat_number).strip()).first()
            if seat:
                seat.status = 'available'
                seat.booking_id = None
                seats_freed += 1
                print(f"DEBUG: Freed seat: {seat_number}")
        
        # Update available seats count
        if show.available_seats + seats_freed <= show.total_seats:
            show.available_seats += seats_freed
        else:
            show.available_seats = show.total_seats
        
        print(f"DEBUG: New available seats: {show.available_seats}")
        
        db.session.commit()
        print("DEBUG: Database commit successful!")
        
        # Prepare detailed flash message with HTML formatting
        flash_message = f'''
        <div class="alert alert-success" role="alert">
            <h5 class="alert-heading">✅ Booking Cancelled Successfully!</h5>
            <hr>
            <div class="row">
                <div class="col-md-6">
                    <p><strong>📋 Booking Details:</strong></p>
                    <ul class="mb-2">
                        <li><strong>Booking ID:</strong> <span class="badge bg-dark">{booking.booking_id}</span></li>
                        <li><strong>Movie:</strong> {movie_title}</li>
                        <li><strong>Show Date & Time:</strong> {show_datetime_str}</li>
                        <li><strong>Theater:</strong> {show.theater}</li>
                        <li><strong>Seats Cancelled:</strong> {seats_str}</li>
                        <li><strong>Number of Seats:</strong> {seats_count}</li>
                    </ul>
                </div>
                <div class="col-md-6">
                    <p><strong>💰 Financial Details:</strong></p>
                    <ul class="mb-2">
                        <li><strong>Original Amount:</strong> ₹{booking.total_amount:.2f}</li>
                        <li><strong>Refund Percentage:</strong> {refund_percentage}%</li>
                        <li><strong>Cancellation Fee:</strong> ₹{cancellation_fee:.2f}</li>
                        <li><strong class="text-success">Refund Amount:</strong> ₹{refund_amount:.2f}</li>
                    </ul>
                </div>
            </div>
            <hr>
            <p class="mb-0">
                <i class="fas fa-info-circle"></i> 
                <strong>Refund Status:</strong> The refund of ₹{refund_amount:.2f} will be processed to your original payment method within 5-7 business days.
                You will receive an email confirmation shortly.
            </p>
        </div>
        '''
        
        # Also show a simplified message for mobile/alternative
        flash_simple = f'✅ Booking {booking.booking_id} cancelled! Refund: ₹{refund_amount:.2f} (80% of ₹{booking.total_amount:.2f}) will be processed in 5-7 days.'
        
        # Store in session to show detailed message
        session['cancellation_details'] = {
            'booking_id': booking.booking_id,
            'movie_title': movie_title,
            'show_datetime': show_datetime_str,
            'theater': show.theater,
            'seats': seats_str,
            'original_amount': booking.total_amount,
            'refund_amount': refund_amount,
            'refund_percentage': refund_percentage,
            'cancellation_fee': cancellation_fee,
            'seats_count': seats_count
        }
        
        # Use the simple flash for now, we'll show detailed on redirect
        flash(Markup(flash_message, 'success'))
        
        # Redirect to a confirmation page or my_bookings
        return redirect(url_for('cancellation_confirmation', booking_id=booking.booking_id))
        
    except Exception as e:
        db.session.rollback()
        print(f"DEBUG: ERROR DETAILS: {str(e)}")
        print(f"DEBUG: ERROR TYPE: {type(e)}")
        import traceback
        traceback.print_exc()
        
        flash(f'❌ Error cancelling booking: {str(e)}', 'danger')
    
    return redirect(url_for('my_bookings'))


# Add this new route for cancellation confirmation page
@app.route('/cancellation-confirmation/<booking_id>')
@login_required
def cancellation_confirmation(booking_id):
    """Show detailed cancellation confirmation"""
    booking = Booking.query.filter_by(booking_id=booking_id).first_or_404()
    
    if booking.user_id != session['user_id']:
        flash('Access denied!', 'danger')
        return redirect(url_for('my_bookings'))
    
    # Get cancellation details from session or calculate
    cancellation_details = session.get('cancellation_details', {})
    
    # If not in session, calculate details
    if not cancellation_details or cancellation_details.get('booking_id') != booking_id:
        show = Show.query.get(booking.show_id)
        movie = Movie.query.get(show.movie_id) if show else None
        
        # Calculate refund details
        refund_percentage = 80
        refund_amount = round(booking.total_amount * (refund_percentage / 100), 2)
        cancellation_fee = round(booking.total_amount * 0.2, 2)
        
        # Parse seats
        seats_list = []
        if booking.seats:
            try:
                seats_list = json.loads(booking.seats)
            except:
                if isinstance(booking.seats, str):
                    seats_list = [s.strip() for s in booking.seats.split(',')]
                else:
                    seats_list = []
        
        seats_str = ", ".join(seats_list) if seats_list else "Not specified"
        
        cancellation_details = {
            'booking_id': booking.booking_id,
            'movie_title': movie.title if movie else "Unknown Movie",
            'show_datetime': f"{show.show_date.strftime('%d %b, %Y')} at {show.show_time.strftime('%I:%M %p')}" if show else "N/A",
            'theater': show.theater if show else "N/A",
            'seats': seats_str,
            'original_amount': booking.total_amount,
            'refund_amount': refund_amount,
            'refund_percentage': refund_percentage,
            'cancellation_fee': cancellation_fee,
            'seats_count': len(seats_list)
        }
    
    # Clear session data
    session.pop('cancellation_details', None)
    
    return render_template('cancellation_confirmation.html', 
                         booking=booking, 
                         details=cancellation_details)

# ========== USER AUTH ROUTES ==========
@app.route('/user/login', methods=['GET', 'POST'])
def user_login():
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        if user and user.is_admin:
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['is_admin'] = user.is_admin
            flash('Login successful!', 'success')
            
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('home'))
        else:
            flash('Invalid username or password!', 'danger')
            return redirect(url_for('user_login'))
    
    return render_template('user_login.html')

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    create_default_admin()
    
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        if user and user.is_admin:
            return redirect(url_for('admin_dashboard'))
        else:
            session.clear()
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if username == 'admin' and password == 'admin123':
            admin = User.query.filter_by(username='admin').first()
            if not admin:
                admin_user = User(
                    username='admin',
                    email='admin@usptheaters.com',
                    password=generate_password_hash('admin123'),
                    is_admin=True
                )
                try:
                    db.session.add(admin_user)
                    db.session.commit()
                    flash('Default admin account created!', 'success')
                    
                    session['user_id'] = admin_user.id
                    session['username'] = admin_user.username
                    session['is_admin'] = True
                    flash('Auto-login successful!', 'success')
                    return redirect(url_for('admin_dashboard'))
                except Exception as e:
                    db.session.rollback()
                    flash(f'Error creating admin: {str(e)}', 'danger')
                    return redirect(url_for('admin_login'))
        
        user = User.query.filter_by(username=username, is_admin=True).first()
        
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['is_admin'] = True
            flash('Admin login successful!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials!', 'danger')
            return redirect(url_for('admin_login'))
    
    return render_template('admin_login.html')

@app.route('/user/register', methods=['GET', 'POST'])
def user_register():
    if 'user_id' in session:
        return redirect(url_for('home'))
    
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('user_register'))
        
        if len(password) < 6:
            flash('Password must be at least 6 characters long!', 'danger')
            return redirect(url_for('user_register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'danger')
            return redirect(url_for('user_register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered!', 'danger')
            return redirect(url_for('user_register'))
        
        hashed_password = generate_password_hash(password)
        new_user = User(
            username=username,
            email=email,
            password=hashed_password,
            is_admin=False
        )
        
        try:
            db.session.add(new_user)
            db.session.commit()
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('user_login'))
        except Exception as e:
            db.session.rollback()
            flash(f'Registration failed: {str(e)}', 'danger')
            return redirect(url_for('user_register'))
    
    return render_template('user_register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('home'))

# ========== ADMIN ROUTES ==========
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    total_movies = Movie.query.count()
    total_shows = Show.query.count()
    total_bookings = Booking.query.count()
    total_revenue = db.session.query(db.func.sum(Booking.total_amount)).filter(Booking.status == 'confirmed').scalar() or 0
    
    recent_bookings = Booking.query.order_by(Booking.booking_date.desc()).limit(10).all()
    
    for booking in recent_bookings:
        show = Show.query.get(booking.show_id)
        booking.show_date = show.show_date if show else None
        booking.show_time = show.show_time if show else None
        booking.theater = show.theater if show else "N/A"
        
        if show:
            movie = Movie.query.get(show.movie_id)
            booking.movie_title = movie.title if movie else "Unknown Movie"
        else:
            booking.movie_title = "Unknown Movie"
        
        try:
            seats_list = json.loads(booking.seats) if booking.seats else []
            booking.seats_display = ", ".join(seats_list)
        except:
            booking.seats_display = booking.seats or "N/A"
    
    return render_template('admin_dash.html', 
                         total_movies=total_movies, 
                         total_shows=total_shows, 
                         total_bookings=total_bookings, 
                         total_revenue=total_revenue, 
                         recent_bookings=recent_bookings,
                         now=datetime.now())

# ADD THE MISSING ADMIN MOVIES ROUTE
@app.route('/admin/movies')
@admin_required
def admin_movies():
    movies = Movie.query.all()
    return render_template('admin_movies.html', movies=movies)

# ========== MOVIE MANAGEMENT ROUTES ==========
@app.route('/admin/add-movie', methods=['GET', 'POST'])
@admin_required
def add_movie():
    """Add a new movie"""
    if request.method == 'POST':
        try:
            # Create theme images list
            theme_images = []
            for i in range(1, 4):
                img_field = f'theme_image_{i}'
                if img_field in request.form and request.form[img_field].strip():
                    theme_images.append(request.form[img_field].strip())
            
            movie = Movie(
                title=request.form['title'],
                description=request.form['description'],
                duration=request.form['duration'],
                genre=request.form['genre'],
                rating=request.form['rating'],
                language=request.form['language'],
                director=request.form['director'],
                cast=request.form['cast'],
                trailer_url=request.form['trailer_url'],
                release_date=datetime.strptime(request.form['release_date'], '%Y-%m-%d').date(),
                poster_prefix=request.form['poster_prefix'],
                theme_images=json.dumps(theme_images) if theme_images else None
            )
            
            db.session.add(movie)
            db.session.commit()
            flash('Movie added successfully!', 'success')
            return redirect(url_for('admin_movies'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error adding movie: {str(e)}', 'danger')
    
    return render_template('add_movie.html')

@app.route('/admin/edit-movie/<int:movie_id>', methods=['GET', 'POST'])
@admin_required
def edit_movie(movie_id):
    """Edit an existing movie"""
    movie = Movie.query.get_or_404(movie_id)
    
    if request.method == 'POST':
        try:
            movie.title = request.form['title']
            movie.description = request.form['description']
            movie.duration = request.form['duration']
            movie.genre = request.form['genre']
            movie.rating = request.form['rating']
            movie.language = request.form['language']
            movie.director = request.form['director']
            movie.cast = request.form['cast']
            movie.trailer_url = request.form['trailer_url']
            movie.release_date = datetime.strptime(request.form['release_date'], '%Y-%m-%d').date()
            movie.poster_prefix = request.form['poster_prefix']
            
            # Handle theme images
            theme_images = []
            for i in range(1, 4):
                img_field = f'theme_image_{i}'
                if img_field in request.form and request.form[img_field].strip():
                    theme_images.append(request.form[img_field].strip())
            
            if theme_images:
                movie.theme_images = json.dumps(theme_images)
            
            db.session.commit()
            flash('Movie updated successfully!', 'success')
            return redirect(url_for('admin_movies'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating movie: {str(e)}', 'danger')
    
    # Parse theme images for display
    theme_images = []
    if movie.theme_images:
        try:
            theme_images = json.loads(movie.theme_images)
        except:
            theme_images = []
    
    # Ensure we have exactly 3 image slots
    while len(theme_images) < 3:
        theme_images.append('')
    
    return render_template('edit_movie.html', movie=movie, theme_images=theme_images)

@app.route('/admin/delete-movie/<int:movie_id>', methods=['POST'])
@admin_required
def delete_movie(movie_id):
    """Delete a movie"""
    movie = Movie.query.get_or_404(movie_id)
    
    # Check if movie has any shows
    show_count = Show.query.filter_by(movie_id=movie_id).count()
    if show_count > 0:
        flash(f'Cannot delete movie! It has {show_count} shows scheduled.', 'danger')
        return redirect(url_for('admin_movies'))
    
    try:
        db.session.delete(movie)
        db.session.commit()
        flash('Movie deleted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting movie: {str(e)}', 'danger')
    
    return redirect(url_for('admin_movies'))

@app.route('/admin/shows')
@admin_required
def admin_shows():
    shows = Show.query.order_by(Show.show_date.desc(), Show.show_time).all()
    movies = Movie.query.all()
    
    for show in shows:
        show.movie_details = Movie.query.get(show.movie_id)
    
    return render_template('admin_shows.html', shows=shows, movies=movies)

# ========== ADD/EDIT/DELETE SHOW ROUTES ==========
@app.route('/admin/add-show', methods=['GET', 'POST'])
@admin_required
def add_show():
    """Add a new show"""
    if request.method == 'POST':
        try:
            show = Show(
                movie_id=int(request.form['movie_id']),
                show_date=datetime.strptime(request.form['show_date'], '%Y-%m-%d').date(),
                show_time=datetime.strptime(request.form['show_time'], '%H:%M').time(),
                theater=request.form['theater'],
                price=float(request.form['price']),
                total_seats=60,
                available_seats=60
            )
            
            db.session.add(show)
            db.session.commit()
            
            # Create seats for this show
            initialize_seats_for_show(show.id)
            
            flash('Show added successfully!', 'success')
            return redirect(url_for('admin_shows'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error adding show: {str(e)}', 'danger')
    
    movies = Movie.query.all()
    return render_template('add_show.html', movies=movies)

@app.route('/admin/edit-show/<int:show_id>', methods=['GET', 'POST'])
@admin_required
def edit_show(show_id):
    """Edit an existing show with all details"""
    show = Show.query.get_or_404(show_id)
    
    if request.method == 'POST':
        try:
            # Get current booked seats before changes
            booked_seats_count = Seat.query.filter_by(show_id=show_id, status='booked').count()
            
            # Update show details
            show.movie_id = int(request.form['movie_id'])
            show.show_date = datetime.strptime(request.form['show_date'], '%Y-%m-%d').date()
            show.show_time = datetime.strptime(request.form['show_time'], '%H:%M').time()
            show.theater = request.form['theater']
            show.price = float(request.form['price'])
            
            # Handle total seats changes
            new_total_seats = int(request.form['total_seats'])
            
            if new_total_seats < booked_seats_count:
                flash(f'Cannot reduce total seats to {new_total_seats}! There are {booked_seats_count} booked seats.', 'danger')
                return redirect(url_for('edit_show', show_id=show_id))
            
            # Update seat capacity if total seats changed
            if new_total_seats != show.total_seats:
                # Get current seat layout
                current_seats = Seat.query.filter_by(show_id=show_id).order_by(Seat.seat_number).all()
                current_seat_numbers = [seat.seat_number for seat in current_seats]
                
                # Standard seat layout for 60 seats (A1-F10)
                rows = ['A', 'B', 'C', 'D', 'E', 'F']
                all_seats = []
                for row in rows:
                    for number in range(1, 11):
                        all_seats.append(f"{row}{number}")
                
                # If new total seats is different, recreate seats
                if new_total_seats != 60:
                    # Delete existing seats
                    Seat.query.filter_by(show_id=show_id).delete()
                    
                    # Create new seats based on new capacity
                    rows_needed = (new_total_seats + 9) // 10  # Ceiling division
                    available_rows = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J'][:rows_needed]
                    
                    new_seats = []
                    seats_created = 0
                    for row in available_rows:
                        for number in range(1, 11):
                            if seats_created < new_total_seats:
                                seat = Seat(
                                    show_id=show_id,
                                    seat_number=f"{row}{number}",
                                    status='available'
                                )
                                new_seats.append(seat)
                                seats_created += 1
                    
                    # If there were booked seats, we need to handle them (simplified approach)
                    # For now, we'll just create all seats as available
                    db.session.add_all(new_seats)
                    show.available_seats = new_total_seats
                else:
                    # Reset to standard 60 seats
                    Seat.query.filter_by(show_id=show_id).delete()
                    initialize_seats_for_show(show_id)
                    show.available_seats = 60 - booked_seats_count
            
            show.total_seats = new_total_seats
            show.available_seats = show.total_seats - booked_seats_count
            
            db.session.commit()
            flash('Show updated successfully!', 'success')
            return redirect(url_for('admin_shows'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating show: {str(e)}', 'danger')
    
    movies = Movie.query.all()
    return render_template('edit_show.html', show=show, movies=movies)

@app.route('/admin/delete-show/<int:show_id>', methods=['POST'])
@admin_required
def delete_show(show_id):
    """Delete a show"""
    show = Show.query.get_or_404(show_id)
    
    try:
        # Delete related seats first
        Seat.query.filter_by(show_id=show_id).delete()
        # Delete related bookings
        Booking.query.filter_by(show_id=show_id).delete()
        # Delete the show
        db.session.delete(show)
        db.session.commit()
        
        flash('Show deleted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting show: {str(e)}', 'danger')
    
    return redirect(url_for('admin_shows'))

@app.route('/admin/bookings')
@admin_required
def admin_bookings():
    # Get filter parameter
    status_filter = request.args.get('status', 'all')
    
    # Base query
    query = Booking.query
    
    # Apply filter
    if status_filter == 'confirmed':
        query = query.filter_by(status='confirmed')
    elif status_filter == 'cancelled':
        query = query.filter_by(status='cancelled')
    
    bookings = query.order_by(Booking.booking_date.desc()).all()
    
    for booking in bookings:
        booking.show_details = Show.query.get(booking.show_id)
        if booking.show_details:
            booking.movie_details = Movie.query.get(booking.show_details.movie_id)
        else:
            booking.movie_details = None
        booking.user_details = User.query.get(booking.user_id)
        
        try:
            booking.seats_list = json.loads(booking.seats) if booking.seats else []
        except:
            booking.seats_list = []
    
    return render_template('admin_booking.html', 
                         bookings=bookings, 
                         status_filter=status_filter)

# ========== ADMIN CANCEL BOOKING ROUTE ==========
@app.route('/admin/booking/cancel/<booking_id>', methods=['POST'])
@admin_required
def admin_cancel_booking(booking_id):
    """Admin cancel booking with 80% refund - IMPROVED WITH DETAILED MESSAGES"""
    booking = Booking.query.filter_by(booking_id=booking_id).first_or_404()
    
    # Check if booking is already cancelled
    if booking.status == 'cancelled':
        flash('ℹ️ Booking is already cancelled! No action taken.', 'info')
        return redirect(url_for('admin_bookings'))
    
    # Get show details
    show = Show.query.get(booking.show_id)
    movie = Movie.query.get(show.movie_id) if show else None
    
    # Get user details
    user = User.query.get(booking.user_id)
    
    # Check if show has already happened
    show_datetime = datetime.combine(show.show_date, show.show_time) if show else None
    current_time = datetime.now()
    
    if show_datetime and show_datetime < current_time:
        flash(f'❌ Cannot cancel booking! The show already happened on {show_datetime.strftime("%d %b, %Y at %I:%M %p")}.', 'danger')
        return redirect(url_for('admin_bookings'))
    
    # Calculate refund details
    refund_percentage = 80  # 80% refund policy
    refund_amount = round(booking.total_amount * (refund_percentage / 100), 2)
    cancellation_fee = round(booking.total_amount * 0.2, 2)  # 20% fee
    
    # Parse seats
    seats_list = []
    if booking.seats:
        try:
            seats_list = json.loads(booking.seats)
        except:
            seats_list = []
    
    seats_count = len(seats_list)
    seats_str = ", ".join(seats_list) if seats_list else "Not specified"
    
    # Update booking status
    booking.status = 'cancelled'
    
    # Free up seats
    for seat_number in seats_list:
        seat = Seat.query.filter_by(show_id=booking.show_id, seat_number=seat_number).first()
        if seat:
            seat.status = 'available'
            seat.booking_id = None
    
    # Update available seats count
    if show:
        show.available_seats += len(seats_list)
    
    try:
        db.session.commit()
        
        # Prepare booking details for flash message
        movie_title = movie.title if movie else "Unknown Movie"
        username = user.username if user else "Unknown User"
        email = user.email if user else "N/A"
        show_datetime_str = show_datetime.strftime('%d %b, %Y at %I:%M %p') if show_datetime else "N/A"
        
        # Detailed flash message with HTML
        flash_message = f'''
        <div class="alert alert-success" role="alert">
            <h5 class="alert-heading">✅ Admin: Booking Cancelled Successfully!</h5>
            <hr>
            <div class="row">
                <div class="col-md-6">
                    <p><strong>📋 Booking Details:</strong></p>
                    <ul class="mb-2">
                        <li><strong>Booking ID:</strong> <span class="badge bg-dark">{booking.booking_id}</span></li>
                        <li><strong>Movie:</strong> {movie_title}</li>
                        <li><strong>Show Date & Time:</strong> {show_datetime_str}</li>
                        <li><strong>Theater:</strong> {show.theater if show else "N/A"}</li>
                        <li><strong>Customer:</strong> {username} ({email})</li>
                        <li><strong>Seats Cancelled:</strong> {seats_str}</li>
                        <li><strong>Number of Seats:</strong> {seats_count}</li>
                    </ul>
                </div>
                <div class="col-md-6">
                    <p><strong>💰 Financial Details:</strong></p>
                    <ul class="mb-2">
                        <li><strong>Original Amount:</strong> ₹{booking.total_amount:.2f}</li>
                        <li><strong>Refund Policy:</strong> {refund_percentage}% refund</li>
                        <li><strong>Cancellation Fee:</strong> ₹{cancellation_fee:.2f}</li>
                        <li><strong class="text-success">Refund Amount:</strong> ₹{refund_amount:.2f}</li>
                        <li><strong>Refund Status:</strong> <span class="badge bg-warning">To be processed</span></li>
                    </ul>
                </div>
            </div>
            <hr>
            <p class="mb-0">
                <i class="fas fa-info-circle"></i> 
                <strong>Admin Notes:</strong> The customer will receive ₹{refund_amount:.2f} refund. 
                Please ensure the refund is processed in the payment system and notify the customer.
                <br>
                <i class="fas fa-history"></i> Cancelled by Admin at {datetime.now().strftime("%I:%M %p on %d %b, %Y")}
            </p>
        </div>
        '''
        
        flash(Markup(flash_message), 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error cancelling booking: {str(e)}', 'danger')
    
    return redirect(url_for('admin_bookings'))

@app.route('/admin/create-january-shows')
@admin_required
def create_january_shows():
    """Create shows for January 15-25, 2026"""
    shows_created = create_shows_for_january_2026()
    
    if shows_created > 0:
        flash(f'✅ Successfully created {shows_created} shows for January 15-25, 2026!', 'success')
    else:
        flash('❌ Failed to create shows. Check if movies exist!', 'danger')
    
    return redirect(url_for('admin_shows'))

@app.route('/admin/delete-all-shows')
@admin_required
def delete_all_shows():
    """Delete all existing shows"""
    try:
        shows_count = Show.query.count()
        bookings_count = Booking.query.count()
        seats_count = Seat.query.count()
        
        # Delete in correct order due to foreign key constraints
        Seat.query.delete()
        Booking.query.delete()
        Show.query.delete()
        db.session.commit()
        
        flash(f'✅ Deleted all shows: {shows_count} shows, {bookings_count} bookings, {seats_count} seats removed', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error deleting shows: {str(e)}', 'danger')
    
    return redirect(url_for('admin_shows'))

@app.route('/admin/initialize-db')
def initialize_db():
    """Initialize database with sample data"""
    with app.app_context():
        db.create_all()
        
        # Create admin user
        create_default_admin()
            
        # Add sample regular user
        sample_user = User.query.filter_by(username='user').first()
        if not sample_user:
            sample_user = User(
                username='user',
                email='user@example.com',
                password=generate_password_hash('user123'),
                is_admin=False
            )
            db.session.add(sample_user)
            
            db.session.commit()
            
            # Add movies
            movies_data = [
                {
                    'title': 'Avengers: Endgame',
                    'poster_prefix': 'av',
                    'description': 'After the devastating events of Infinity War, the Avengers assemble once more to reverse Thanos actions.',
                    'duration': '3h 2m',
                    'genre': 'Action, Adventure, Drama',
                    'rating': 'PG-13',
                    'language': 'English',
                    'director': 'Anthony Russo, Joe Russo',
                    'cast': 'Robert Downey Jr., Chris Evans, Mark Ruffalo',
                    'trailer_url': 'https://www.youtube.com/watch?v=TcMBFSGVi1c',
                    'release_date': datetime(2019, 4, 26).date()
                },
                {
                    'title': 'The Lion King',
                    'poster_prefix': 'lk',
                    'description': 'After the murder of his father, a young lion prince flees his kingdom only to learn the true meaning of responsibility.',
                    'duration': '1h 58m',
                    'genre': 'Animation, Adventure, Drama',
                    'rating': 'PG',
                    'language': 'English',
                    'director': 'Jon Favreau',
                    'cast': 'Donald Glover, Beyoncé, Seth Rogen',
                    'trailer_url': 'https://www.youtube.com/watch?v=7TavVZMewpY',
                    'release_date': datetime(2019, 7, 19).date()
                },
                {
                    'title': 'Dune: Part Two',
                    'poster_prefix': 'du',
                    'description': 'Paul Atreides unites with Chani and the Fremen while on a warpath of revenge against the conspirators who destroyed his family.',
                    'duration': '2h 46m',
                    'genre': 'Action, Adventure, Drama',
                    'rating': 'PG-13',
                    'language': 'English',
                    'director': 'Denis Villeneuve',
                    'cast': 'Timothée Chalamet, Zendaya, Rebecca Ferguson',
                    'trailer_url': 'https://www.youtube.com/watch?v=Way9Dexny3w',
                    'release_date': datetime(2024, 3, 1).date()
                },
                {
                    'title': 'Inception',
                    'poster_prefix': 'in',
                    'description': 'A thief who steals corporate secrets through dream-sharing technology is given the inverse task of planting an idea.',
                    'duration': '2h 28m',
                    'genre': 'Action, Adventure, Sci-Fi',
                    'rating': 'PG-13',
                    'language': 'English',
                    'director': 'Christopher Nolan',
                    'cast': 'Leonardo DiCaprio, Joseph Gordon-Levitt, Ellen Page',
                    'trailer_url': 'https://www.youtube.com/watch?v=YoHD9XEInc0',
                    'release_date': datetime(2010, 7, 16).date()
                },
                {
                    'title': 'Spider-Man: No Way Home',
                    'poster_prefix': 'sp',
                    'description': 'With Spider-Mans identity now revealed, Peter asks Doctor Strange for help, unleashing the multiverse.',
                    'duration': '2h 28m',
                    'genre': 'Action, Adventure, Fantasy',
                    'rating': 'PG-13',
                    'language': 'English',
                    'director': 'Jon Watts',
                    'cast': 'Tom Holland, Zendaya, Benedict Cumberbatch',
                    'trailer_url': 'https://www.youtube.com/watch?v=JfVOs4VSpmA',
                    'release_date': datetime(2021, 12, 17).date()
                }
            ]
            
            for movie_data in movies_data:
                theme_images = json.dumps([
                    f"{movie_data['poster_prefix']}_1.jpg",
                    f"{movie_data['poster_prefix']}_2.jpg",
                    f"{movie_data['poster_prefix']}_3.jpg"
                ])
                movie = Movie(
                    title=movie_data['title'],
                    description=movie_data['description'],
                    duration=movie_data['duration'],
                    genre=movie_data['genre'],
                    rating=movie_data['rating'],
                    language=movie_data['language'],
                    director=movie_data['director'],
                    cast=movie_data['cast'],
                    trailer_url=movie_data['trailer_url'],
                    release_date=movie_data['release_date'],
                    poster_prefix=movie_data['poster_prefix'],
                    theme_images=theme_images
                )
                db.session.add(movie)
            
            db.session.commit()
            
            # Create shows for January 15-25, 2026
            shows_created = create_shows_for_january_2026()
            
            flash(f'✅ Database initialized! Created {shows_created} shows for January 15-25, 2026!', 'success')
        else:
            flash('Database already initialized!', 'info')
            create_default_admin()
    
    return redirect(url_for('home'))

# ========== TEST ROUTES ==========
@app.route('/test-cancel')
@login_required
def test_cancel():
    """Test cancellation without UI"""
    # Get first booking
    booking = Booking.query.filter_by(user_id=session['user_id']).first()
    
    if not booking:
        return "No bookings found for current user"
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Cancel</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0-alpha1/dist/css/bootstrap.min.css" rel="stylesheet">
    </head>
    <body class="container mt-5">
        <h1>Test Cancel for Booking: {booking.booking_id}</h1>
        <div class="card">
            <div class="card-body">
                <p><strong>Status:</strong> {booking.status}</p>
                <p><strong>Seats:</strong> {booking.seats}</p>
                <p><strong>Amount:</strong> ₹{booking.total_amount}</p>
                <form action="/cancel-booking/{booking.booking_id}" method="POST">
                    <button type="submit" class="btn btn-danger">Test Cancel This Booking</button>
                </form>
            </div>
        </div>
        <p class="mt-3"><a href="/my-bookings" class="btn btn-primary">Back to My Bookings</a></p>
    </body>
    </html>
    """

# ========== DEBUG ROUTES ==========
@app.route('/debug/my-dates')
@login_required
def debug_my_dates():
    """Debug route to check actual booking dates"""
    user_id = session['user_id']
    bookings = Booking.query.filter_by(user_id=user_id).all()
    
    debug_info = []
    for booking in bookings:
        show = Show.query.get(booking.show_id)
        debug_info.append({
            'booking_id': booking.booking_id,
            'booking_date': booking.booking_date.strftime('%Y-%m-%d %H:%M:%S'),
            'show_date': show.show_date.strftime('%Y-%m-%d') if show else None,
            'show_time': show.show_time.strftime('%H:%M:%S') if show else None,
            'status': booking.status,
            'current_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
    
    return jsonify(debug_info)

@app.route('/debug/shows-data')
def debug_shows_data():
    """Debug route to check shows data"""
    shows = Show.query.order_by(Show.show_date, Show.show_time).all()
    movies = Movie.query.all()
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Debug Shows Data</title>
        <style>
            body {{ font-family: Arial, sans-serif; padding: 20px; }}
            table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
            th, td {{ border: 1px solid #ddd; padding: 10px; text-align: left; }}
            th {{ background-color: #4e73df; color: white; }}
            .success {{ color: green; font-weight: bold; }}
            .error {{ color: red; font-weight: bold; }}
        </style>
    </head>
    <body>
        <h1>Database Status</h1>
        <p><strong>Total Movies:</strong> {len(movies)}</p>
        <p><strong>Total Shows:</strong> {len(shows)}</p>
        
        <h2>Shows in Database</h2>
    """
    
    if shows:
        html += """
        <table>
            <tr><th>ID</th><th>Movie</th><th>Date</th><th>Time</th><th>Theater</th><th>Price</th><th>Available Seats</th></tr>
        """
        
        for show in shows:
            movie = Movie.query.get(show.movie_id)
            movie_title = movie.title if movie else f"Movie ID: {show.movie_id}"
            html += f"""
            <tr>
                <td>{show.id}</td>
                <td>{movie_title}</td>
                <td>{show.show_date}</td>
                <td>{show.show_time.strftime('%I:%M %p')}</td>
                <td>{show.theater}</td>
                <td>₹{show.price}</td>
                <td>{show.available_seats}/60</td>
            </tr>
            """
        
        html += "</table>"
    else:
        html += "<p class='error'>No shows found in database!</p>"
    
    html += """
        <h2>Actions</h2>
        <ul>
            <li><a href="/admin/create-january-shows">Create January Shows (15-25 Jan 2026)</a></li>
            <li><a href="/admin/delete-all-shows">Delete All Shows</a></li>
            <li><a href="/admin/initialize-db">Initialize Full Database</a></li>
        </ul>
    </body>
    </html>
    """
    
    return html

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        create_default_admin()
    app.run(host='0.0.0.0', port=5000, debug=True)