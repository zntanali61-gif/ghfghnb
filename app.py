import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# تكوين التطبيق
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-12345' # يجب تغييره في الإنتاج
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hrms.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 # 16MB max upload

# التأكد من وجود مجلد الصور
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# --- نماذج قاعدة البيانات (Models) ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(50), default='admin') # admin, hr, employee

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255))
    employees = db.relationship('Employee', backref='department', lazy=True)

class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    # البيانات الشخصية
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    photo_filename = db.Column(db.String(255), default='default.jpg')
    
    # البيانات الوظيفية
    job_title = db.Column(db.String(100))
    department_id = db.Column(db.Integer, db.ForeignKey('department.id'))
    hire_date = db.Column(db.Date, default=datetime.utcnow)
    status = db.Column(db.String(50), default='Active') # Active, On Leave, Terminated
    
    # الرواتب
    basic_salary = db.Column(db.Float, default=0.0)
    allowances = db.Column(db.Float, default=0.0) # بدلات
    
    leaves = db.relationship('Leave', backref='employee', lazy=True)
    payrolls = db.relationship('Payroll', backref='employee', lazy=True)
    performance_reviews = db.relationship('PerformanceReview', backref='employee', lazy=True)

class PerformanceReview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    review_date = db.Column(db.Date, default=datetime.utcnow)
    rating = db.Column(db.Integer) # 1 to 5
    comments = db.Column(db.Text)
    goals = db.Column(db.Text) # الأهداف للفترة القادمة

class Leave(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    leave_type = db.Column(db.String(50)) # سنوية، مرضية، استثنائية
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.Text)
    status = db.Column(db.String(50), default='Pending') # Pending, Approved, Rejected

class Payroll(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    month = db.Column(db.String(20), nullable=False) # e.g., "2023-10"
    basic_salary = db.Column(db.Float)
    allowances = db.Column(db.Float)
    deductions = db.Column(db.Float, default=0.0)
    net_salary = db.Column(db.Float)
    payment_date = db.Column(db.Date, default=datetime.utcnow)

# --- إعداد مدير تسجيل الدخول ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- المسارات (Routes) ---

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('بيانات الدخول غير صحيحة', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    emp_count = Employee.query.count()
    dept_count = Department.query.count()
    leave_count = Leave.query.filter_by(status='Pending').count()
    return render_template('dashboard.html', emp_count=emp_count, dept_count=dept_count, leave_count=leave_count)

# --- إدارة الموظفين ---
@app.route('/employees')
@login_required
def employees():
    all_employees = Employee.query.all()
    return render_template('employees.html', employees=all_employees)

@app.route('/employee/add', methods=['GET', 'POST'])
@login_required
def add_employee():
    departments = Department.query.all()
    if request.method == 'POST':
        name = request.form.get('name')
        job_title = request.form.get('job_title')
        dept_id = request.form.get('department_id')
        salary = request.form.get('salary')
        phone = request.form.get('phone')
        
        # معالجة الصورة
        file = request.files['photo']
        filename = 'default.png'
        if file and file.filename:
            filename = secure_filename(file.filename)
            # إضافة طابع زمني لتجنب تكرار الأسماء
            filename = f"{datetime.now().timestamp()}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        new_emp = Employee(
            name=name,
            job_title=job_title,
            department_id=dept_id,
            basic_salary=float(salary) if salary else 0.0,
            phone=phone,
            photo_filename=filename
        )
        db.session.add(new_emp)
        db.session.commit()
        flash('تم إضافة الموظف بنجاح', 'success')
        return redirect(url_for('employees'))
        
    return render_template('add_employee.html', departments=departments)

@app.route('/employee/<int:id>')
@login_required
def employee_profile(id):
    employee = Employee.query.get_or_404(id)
    return render_template('employee_profile.html', employee=employee)

# --- إدارة الإجازات ---
@app.route('/leaves', methods=['GET', 'POST'])
@login_required
def leaves():
    if request.method == 'POST':
        emp_id = request.form.get('employee_id')
        l_type = request.form.get('leave_type')
        start = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d')
        end = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d')
        reason = request.form.get('reason')
        
        new_leave = Leave(employee_id=emp_id, leave_type=l_type, start_date=start, end_date=end, reason=reason)
        db.session.add(new_leave)
        db.session.commit()
        flash('تم تقديم طلب الإجازة', 'success')
        
    leaves = Leave.query.all()
    employees = Employee.query.all()
    return render_template('leaves.html', leaves=leaves, employees=employees)

# --- الرواتب ---
@app.route('/payrolls', methods=['GET', 'POST'])
@login_required
def payrolls():
    if request.method == 'POST':
        emp_id = request.form.get('employee_id')
        month = request.form.get('month')
        allowances = float(request.form.get('allowances', 0))
        deductions = float(request.form.get('deductions', 0))
        
        employee = Employee.query.get(emp_id)
        if employee:
            net_salary = employee.basic_salary + allowances - deductions
            new_payroll = Payroll(
                employee_id=emp_id,
                month=month,
                basic_salary=employee.basic_salary,
                allowances=allowances,
                deductions=deductions,
                net_salary=net_salary
            )
            db.session.add(new_payroll)
            db.session.commit()
            flash('تم إصدار الراتب بنجاح', 'success')
            
    payrolls = Payroll.query.order_by(Payroll.payment_date.desc()).all()
    employees = Employee.query.all()
    return render_template('payrolls.html', payrolls=payrolls, employees=employees)

# --- الأداء والتقييم ---
@app.route('/performance', methods=['GET', 'POST'])
@login_required
def performance():
    if request.method == 'POST':
        emp_id = request.form.get('employee_id')
        rating = request.form.get('rating')
        comments = request.form.get('comments')
        goals = request.form.get('goals')
        
        new_review = PerformanceReview(
            employee_id=emp_id,
            rating=rating,
            comments=comments,
            goals=goals
        )
        db.session.add(new_review)
        db.session.commit()
        flash('تم حفظ التقييم بنجاح', 'success')
        
    reviews = PerformanceReview.query.order_by(PerformanceReview.review_date.desc()).all()
    employees = Employee.query.all()
    return render_template('performance.html', reviews=reviews, employees=employees)

# --- التهيئة الأولية (للبيانات التجريبية) ---
def create_initial_data():
    with app.app_context():
        db.create_all()
        if not User.query.first():
            admin = User(username='admin', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)
            
            # إضافة أقسام افتراضية
            d1 = Department(name='الموارد البشرية', description='إدارة شؤون الموظفين')
            d2 = Department(name='التقنية', description='الدعم الفني والبرمجة')
            d3 = Department(name='المالية', description='الحسابات والرواتب')
            db.session.add_all([d1, d2, d3])
            
            db.session.commit()

if __name__ == '__main__':
    create_initial_data()
    app.run(debug=True)
