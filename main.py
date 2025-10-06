# main.py
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
from typing import Optional, List
import sqlite3
import hashlib
import secrets
import json

# Database setup
SQLALCHEMY_DATABASE_URL = "sqlite:///./parking_system.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Database Models
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    phone = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    bookings = relationship("Booking", back_populates="user")

class Location(Base):
    __tablename__ = "locations"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    address = Column(String, nullable=False)
    total_slots = Column(Integer, nullable=False)
    
    slots = relationship("ParkingSlot", back_populates="location")

class ParkingSlot(Base):
    __tablename__ = "parking_slots"
    
    id = Column(Integer, primary_key=True, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"))
    slot_number = Column(String, nullable=False)
    vehicle_type = Column(String, nullable=False)  # "2_wheeler" or "4_wheeler"
    is_occupied = Column(Boolean, default=False)
    
    location = relationship("Location", back_populates="slots")
    bookings = relationship("Booking", back_populates="slot")

class Booking(Base):
    __tablename__ = "bookings"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    slot_id = Column(Integer, ForeignKey("parking_slots.id"))
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    duration_hours = Column(Integer, nullable=False)
    amount = Column(Float, nullable=False)
    payment_status = Column(String, default="pending")  # pending, completed, failed
    booking_status = Column(String, default="active")  # active, completed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="bookings")
    slot = relationship("ParkingSlot", back_populates="bookings")

# Pydantic Models
class UserCreate(BaseModel):
    name: str
    email: EmailStr
    phone: str
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    
    class Config:
        from_attributes = True

class LocationResponse(BaseModel):
    id: int
    name: str
    address: str
    total_slots: int
    available_2_wheeler: int
    available_4_wheeler: int
    
    class Config:
        from_attributes = True

class ParkingSlotResponse(BaseModel):
    id: int
    slot_number: str
    vehicle_type: str
    is_occupied: bool
    
    class Config:
        from_attributes = True

class BookingCreate(BaseModel):
    slot_id: int
    duration_hours: int
    vehicle_type: str

class PaymentCreate(BaseModel):
    booking_id: int
    card_number: str
    card_holder: str
    expiry_month: int
    expiry_year: int
    cvv: str

class BookingResponse(BaseModel):
    id: int
    slot_number: str
    location_name: str
    start_time: datetime
    end_time: datetime
    duration_hours: int
    amount: float
    payment_status: str
    booking_status: str
    
    class Config:
        from_attributes = True

# FastAPI app
app = FastAPI(title="Smart Parking System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()

# Database dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Utility functions
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, hashed_password: str) -> bool:
    return hash_password(password) == hashed_password

def create_access_token(user_id: int) -> str:
    return f"user_{user_id}_{secrets.token_urlsafe(32)}"

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    token = credentials.credentials
    try:
        user_id = int(token.split("_")[1])
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid token")
        return user
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

# Initialize database with seed data
def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    
    # Check if data already exists
    if db.query(Location).count() > 0:
        db.close()
        return
    
    # Chennai locations with realistic data
    locations_data = [
        {"name": "T. Nagar Commercial Complex", "address": "T. Nagar, Chennai - 600017", "total_slots": 35},
        {"name": "Express Avenue Mall", "address": "Royapettah, Chennai - 600014", "total_slots": 40},
        {"name": "Chennai Central Railway Station", "address": "Central Railway Station, Chennai - 600003", "total_slots": 45},
        {"name": "Marina Beach Parking", "address": "Marina Beach Road, Chennai - 600013", "total_slots": 30},
        {"name": "Besant Nagar Beach", "address": "Besant Nagar, Chennai - 600090", "total_slots": 25},
        {"name": "Phoenix MarketCity", "address": "Velachery, Chennai - 600042", "total_slots": 50},
        {"name": "Forum Vijaya Mall", "address": "Vadapalani, Chennai - 600026", "total_slots": 38},
        {"name": "Anna University", "address": "Guindy, Chennai - 600025", "total_slots": 42},
        {"name": "Chennai Airport", "address": "Meenambakkam, Chennai - 600027", "total_slots": 60},
        {"name": "Egmore Museum", "address": "Egmore, Chennai - 600008", "total_slots": 32}
    ]
    
    for loc_data in locations_data:
        location = Location(**loc_data)
        db.add(location)
        db.flush()
        
        # Create parking slots for each location
        for i in range(1, loc_data["total_slots"] + 1):
            # 60% 4-wheeler slots, 40% 2-wheeler slots
            vehicle_type = "4_wheeler" if i <= (loc_data["total_slots"] * 0.6) else "2_wheeler"
            # Randomly occupy about 30% of slots
            is_occupied = (i % 3 == 0)
            
            slot = ParkingSlot(
                location_id=location.id,
                slot_number=f"P{i:03d}",
                vehicle_type=vehicle_type,
                is_occupied=is_occupied
            )
            db.add(slot)
    
    db.commit()
    db.close()

# API Routes
@app.post("/register", response_model=dict)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    # Check if user exists
    if db.query(User).filter(User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    db_user = User(
        name=user.name,
        email=user.email,
        phone=user.phone,
        password_hash=hash_password(user.password)
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    
    token = create_access_token(db_user.id)
    return {"message": "Registration successful", "token": token, "user": UserResponse.from_orm(db_user)}

@app.post("/login", response_model=dict)
def login_user(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()
    if not db_user or not verify_password(user.password, db_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token(db_user.id)
    return {"message": "Login successful", "token": token, "user": UserResponse.from_orm(db_user)}

@app.get("/locations", response_model=List[LocationResponse])
def get_locations(db: Session = Depends(get_db)):
    locations = db.query(Location).all()
    result = []
    
    for location in locations:
        available_2_wheeler = db.query(ParkingSlot).filter(
            ParkingSlot.location_id == location.id,
            ParkingSlot.vehicle_type == "2_wheeler",
            ParkingSlot.is_occupied == False
        ).count()
        
        available_4_wheeler = db.query(ParkingSlot).filter(
            ParkingSlot.location_id == location.id,
            ParkingSlot.vehicle_type == "4_wheeler",
            ParkingSlot.is_occupied == False
        ).count()
        
        result.append(LocationResponse(
            id=location.id,
            name=location.name,
            address=location.address,
            total_slots=location.total_slots,
            available_2_wheeler=available_2_wheeler,
            available_4_wheeler=available_4_wheeler
        ))
    
    return result

@app.get("/locations/{location_id}/slots", response_model=List[ParkingSlotResponse])
def get_location_slots(location_id: int, vehicle_type: str, db: Session = Depends(get_db)):
    slots = db.query(ParkingSlot).filter(
        ParkingSlot.location_id == location_id,
        ParkingSlot.vehicle_type == vehicle_type
    ).all()
    
    return [ParkingSlotResponse.from_orm(slot) for slot in slots]

@app.post("/bookings", response_model=dict)
def create_booking(booking: BookingCreate, current_user: User = Depends(verify_token), db: Session = Depends(get_db)):
    # Check slot availability
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == booking.slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Slot not found")
    
    if slot.is_occupied:
        raise HTTPException(status_code=400, detail="Slot already occupied")
    
    if slot.vehicle_type != booking.vehicle_type:
        raise HTTPException(status_code=400, detail="Vehicle type mismatch")
    
    # Calculate amount (â‚¹20/hour for 2-wheeler, â‚¹50/hour for 4-wheeler)
    hourly_rate = 20 if booking.vehicle_type == "2_wheeler" else 50
    amount = hourly_rate * booking.duration_hours
    
    # Create booking
    start_time = datetime.utcnow()
    end_time = start_time + timedelta(hours=booking.duration_hours)
    
    db_booking = Booking(
        user_id=current_user.id,
        slot_id=booking.slot_id,
        start_time=start_time,
        end_time=end_time,
        duration_hours=booking.duration_hours,
        amount=amount,
        payment_status="pending"
    )
    db.add(db_booking)
    db.commit()
    db.refresh(db_booking)
    
    return {"message": "Booking created", "booking_id": db_booking.id, "amount": amount}

@app.post("/payment", response_model=dict)
def process_payment(payment: PaymentCreate, current_user: User = Depends(verify_token), db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(Booking.id == payment.booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    if booking.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Simulate payment processing (always success for demo)
    booking.payment_status = "completed"
    
    # Mark slot as occupied
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == booking.slot_id).first()
    slot.is_occupied = True
    
    db.commit()
    
    return {"message": "Payment successful", "booking_id": booking.id}

@app.get("/my-bookings", response_model=List[BookingResponse])
def get_my_bookings(current_user: User = Depends(verify_token), db: Session = Depends(get_db)):
    bookings = db.query(Booking).filter(Booking.user_id == current_user.id).all()
    result = []
    
    for booking in bookings:
        result.append(BookingResponse(
            id=booking.id,
            slot_number=booking.slot.slot_number,
            location_name=booking.slot.location.name,
            start_time=booking.start_time,
            end_time=booking.end_time,
            duration_hours=booking.duration_hours,
            amount=booking.amount,
            payment_status=booking.payment_status,
            booking_status=booking.booking_status
        ))
    
    return result

@app.post("/bookings/{booking_id}/release", response_model=dict)
def release_booking(booking_id: int, current_user: User = Depends(verify_token), db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    if booking.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Release slot and update booking
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == booking.slot_id).first()
    slot.is_occupied = False
    booking.booking_status = "completed"
    
    db.commit()
    
    return {"message": "Slot released successfully"}

@app.on_event("startup")
def startup_event():
    init_db()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)