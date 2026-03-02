import os
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import pytz
from collections import Counter
from functools import wraps

app = Flask(__name__)
app.secret_key = "shreyas_master_sync_v8"

# ADMIN CREDENTIALS
ADMIN_USERNAME = "shreyas"
ADMIN_PASSWORD = "password123"

# --- FOLDER & DATABASE CONFIG ---
base_dir = os.path.abspath(os.path.dirname(__file__))
instance_path = os.path.join(base_dir, 'instance')
UPLOAD_FOLDER = os.path.join(base_dir, 'static', 'uploads')

if not os.path.exists(instance_path): os.makedirs(instance_path)
if not os.path.exists(UPLOAD_FOLDER): os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(instance_path, 'dishes.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Serve images correctly
@app.route('/static/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

def get_ist_time():
    return datetime.now(pytz.timezone('Asia/Kolkata'))

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated_function

# --- DATABASE TABLES ---
class Dish(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text)
    image_file = db.Column(db.String(100))
    is_available = db.Column(db.Boolean, default=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    cust_name = db.Column(db.String(100))
    cust_phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    items = db.Column(db.Text)
    total_price = db.Column(db.Integer)
    estimated_time = db.Column(db.String(50))
    status = db.Column(db.String(20), default="Pending")
    date_ordered = db.Column(db.DateTime, default=get_ist_time)

# --- CUSTOMER ROUTES ---
@app.route("/")
@app.route("/see")
def see():
    all_dishes = Dish.query.all()
    cart_count = len(session.get('cart', []))
    return render_template("customer.html", data=all_dishes, cart_count=cart_count)

@app.route("/add_to_cart/<int:id>")
def add_to_cart(id):
    if 'cart' not in session: session['cart'] = []
    cart = session['cart']
    cart.append(id)
    session['cart'] = cart
    return redirect(url_for('see'))

@app.route("/remove_from_cart/<int:id>")
def remove_from_cart(id):
    cart = session.get('cart', [])
    if id in cart:
        cart.remove(id)
        session['cart'] = cart
    return redirect(url_for('view_cart'))

@app.route("/buy_now/<int:id>")
def buy_now(id):
    session['cart'] = [id]
    return redirect(url_for('billing'))

# FIXED: This function MUST be named 'view_cart' to match your HTML
@app.route("/cart")
def view_cart():
    cart_ids = session.get('cart', [])
    counts = Counter(cart_ids)
    items_qty, total = [], 0
    for d_id, qty in counts.items():
        dish = Dish.query.get(d_id)
        if dish:
            items_qty.append({'dish': dish, 'qty': qty, 'subtotal': dish.price * qty})
            total += dish.price * qty
    return render_template("cart.html", items=items_qty, total=total)

@app.route("/billing")
def billing():
    cart_ids = session.get('cart', [])
    if not cart_ids: return redirect(url_for('see'))
    counts = Counter(cart_ids)
    total = 0
    items_list = []
    for d_id, qty in counts.items():
        dish = Dish.query.get(d_id)
        if dish:
            total += (dish.price * qty)
            items_list.append(f"{dish.name} x{qty}")
    session['temp_total'] = total
    session['temp_items'] = ", ".join(items_list)
    return render_template("billing.html", total=total)

@app.route("/confirm_order", methods=["POST"])
def confirm_order():
    eta = (get_ist_time() + timedelta(minutes=45)).strftime('%I:%M %p')
    new_order = Order(
        cust_name=request.form.get("cust_name"),
        cust_phone=request.form.get("cust_phone"),
        address=request.form.get("cust_address"),
        items=session.get('temp_items', "Order"),
        total_price=session.get('temp_total', 0),
        estimated_time=eta
    )
    db.session.add(new_order)
    db.session.commit()
    session.pop('cart', None)
    return redirect(url_for('see'))

@app.route("/track")
def track_page():
    return render_template("track.html")

# --- ADMIN ROUTES ---
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("user") == ADMIN_USERNAME and request.form.get("pass") == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin"))
    return render_template("login.html")

@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if request.method == "POST":
        file = request.files.get("photo")
        filename = secure_filename(file.filename) if file else None
        if filename: file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        raw_price = request.form.get("price")
        price_val = int(raw_price) if raw_price and raw_price.strip() else 0
        new_dish = Dish(name=request.form.get("name"), price=price_val, 
                        description=request.form.get("desc"), image_file=filename)
        db.session.add(new_dish)
        db.session.commit()
        return redirect(url_for('admin'))
    return render_template("admin.html", data=Dish.query.all())

@app.route("/toggle_stock/<int:id>")
@login_required
def toggle_stock(id):
    dish = Dish.query.get_or_404(id)
    dish.is_available = not dish.is_available
    db.session.commit()
    return redirect(url_for('admin'))

@app.route("/delete_dish/<int:id>")
@login_required
def delete_dish(id):
    dish = Dish.query.get_or_404(id)
    db.session.delete(dish)
    db.session.commit()
    return redirect(url_for('admin'))

@app.route("/update_status/<int:id>/<string:status>")
@login_required
def update_status(id, status):
    order = Order.query.get_or_404(id)
    order.status = status
    db.session.commit()
    return jsonify({"success": True})

@app.route("/print_bill/<int:id>")
@login_required
def print_bill(id):
    order = Order.query.get_or_404(id)
    return render_template("receipt.html", order=order)

@app.route("/api/admin/orders")
@login_required
def api_admin_orders():
    orders = Order.query.order_by(Order.date_ordered.desc()).all()
    revenue = sum(o.total_price for o in orders if o.status == "Delivered")
    return jsonify({
        "orders": [{"id": o.id, "name": o.cust_name, "items": o.items, "status": o.status, "price": o.total_price} for o in orders],
        "revenue": revenue, "count": len(orders)
    })

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5001)
