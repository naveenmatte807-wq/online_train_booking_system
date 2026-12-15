'''import mysql.connector as db
con=db.connect(user='root',password='nav@123',\
               host='localhost',database='train')
#print(con)
cur=con.cursor()
cur.execute('select * from seats')
data=cur.fetchall()
print(data)
cur.close()
con.close()'''
import mysql.connector
import random
from datetime import date, datetime

# Database Connection
def get_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",        
        password="nav@123",
        database="train"
    )

# Generate Unique PNR
def generate_pnr():
    return "PNR" + str(random.randint(1000000, 9999999))

# 1. Search Trains
def search_trains():
    conn = get_connection()
    cursor = conn.cursor()
    
    source = input("Enter Source Code (e.g., NDLS): ").strip().upper()
    dest = input("Enter Destination Code (e.g., TVCL): ").strip().upper()
    
    query = "SELECT train_id, train_no, train_name, source, destination, distance FROM trains WHERE source = %s AND destination = %s"
    cursor.execute(query, (source, dest))
    results = cursor.fetchall()
    
    print("\n--- AVAILABLE TRAINS ---")
    if not results:
        print("No trains found for this route.")
    else:
        for row in results:
            print(f"ID: {row[0]} | Train No: {row[1]} | Name: {row[2]} | Route: {row[3]} -> {row[4]} ({row[5]} km)")
            
    cursor.close()
    conn.close()

# 2. Check Seat Availability
def check_seats():
    conn = get_connection()
    cursor = conn.cursor()
    
    train_id = int(input("Enter Train ID: "))
    class_type = input("Enter Class (SL, 3A, 2A, 1A): ").strip().upper()
    
    query = "SELECT seat_id, seat_no, status FROM seats WHERE train_id = %s AND class_type = %s"
    cursor.execute(query, (train_id, class_type))
    seats = cursor.fetchall()
    
    available_count = 0
    print(f"\n--- SEATS IN CLASS {class_type} ---")
    for seat in seats:
        print(f"Seat No: {seat[1]} | Status: {seat[2]}")
        if seat[2] == "Available":
            available_count += 1
            
    print(f"Total Available Seats: {available_count}")
    cursor.close()
    conn.close()

# 3. Book Ticket (With Automatic Seat / RAC / WL Allocation)
def book_ticket():
    conn = get_connection()
    cursor = conn.cursor()
    
    user_id = int(input("Enter User ID (e.g., 1): "))
    schedule_id = int(input("Enter Schedule ID (e.g., 10): "))
    class_type = input("Enter Class (SL, 3A, 2A, 1A): ").strip().upper()
    num_passengers = int(input("Enter Number of Passengers: "))
    
    # Ticket pricing by class
    fares = {"SL": 300, "3A": 850, "2A": 1250, "1A": 2100}
    ticket_price = fares.get(class_type, 500)
    total_amount = ticket_price * num_passengers
    
    # Check available seats
    cursor.execute(
        "SELECT seat_id, seat_no FROM seats WHERE schedule_id = %s AND class_type = %s AND status = 'Available' LIMIT %s",
        (schedule_id, class_type, num_passengers)
    )
    available_seats = cursor.fetchall()
    
    # Determine Booking Status (Confirmed -> RAC -> WL)
    if len(available_seats) == num_passengers:
        booking_status = "Confirmed"
        for seat in available_seats:
            cursor.execute("UPDATE seats SET status = 'Booked' WHERE seat_id = %s", (seat[0],))
    else:
        # Check current RAC count for this schedule
        cursor.execute("SELECT COUNT(*) FROM bookings WHERE schedule_id = %s AND status = 'RAC'", (schedule_id,))
        rac_count = cursor.fetchone()[0]
        if rac_count < 2:  
            booking_status = "RAC"
        else:
            booking_status = "WL"
            
    pnr = generate_pnr()
    today = date.today()
    
    # Insert into bookings table
    cursor.execute(
        "INSERT INTO bookings (pnr, user_id, schedule_id, booking_date, total_amount, status) VALUES (%s, %s, %s, %s, %s, %s)",
        (pnr, user_id, schedule_id, today, total_amount, booking_status)
    )
    booking_id = cursor.lastrowid
    
    # Inserting Passenger Details
    for i in range(num_passengers):
        print(f"\nEnter Details for Passenger {i + 1}:")
        name = input("Name: ")
        age = int(input("Age: "))
        gender = input("Gender (M/F/O): ").upper()
        berth = input("Berth Preference (Lower/Middle/Upper): ")
        cursor.execute(
            "INSERT INTO passengers (booking_id, name, age, gender, berth_preference) VALUES (%s, %s, %s, %s, %s)",
            (booking_id, name, age, gender, berth)
        )
        
    conn.commit()
    print("\n--- BOOKING SUCCESSFUL ---")
    print(f"PNR: {pnr} | Status: {booking_status} | Total Paid: Rs. {total_amount}")
    
    cursor.close()
    conn.close()
#cancelation of ticket
def cancel_ticket():
    conn = get_connection()
    cursor = conn.cursor()
    
    pnr = input("Enter PNR to Cancel: ").strip().upper()
    reason = input("Enter Cancellation Reason: ")
    
    cursor.execute("SELECT booking_id, schedule_id, booking_date, total_amount, status FROM bookings WHERE pnr = %s", (pnr,))
    booking = cursor.fetchone()
    
    if not booking:
        print("Invalid PNR!")
        cursor.close()
        conn.close()
        return
        
    booking_id, schedule_id, booking_date, total_amount, current_status = booking
    if current_status == "Cancelled":
        print("This ticket is already cancelled.")
        cursor.close()
        conn.close()
        return

    # Refund Rule: Before 24h = Full Refund, After 24h = 50% Partial Refund
    if isinstance(booking_date,datetime):
        booking_day=booking_date.date()
    else:
        booking_day=booking_date
    days_passed = (date.today() - booking_day).days
    if days_passed == 0:
        refund_amount = float(total_amount)
    else:
        refund_amount = float(total_amount) * 0.50
        
    # Update Booking to Cancelled
    cursor.execute("UPDATE bookings SET status = 'Cancelled' WHERE booking_id = %s", (booking_id,))
    cursor.execute(
        "INSERT INTO cancellations (booking_id, cancel_date, refund_amount, reason) VALUES (%s, %s, %s, %s)",
        (booking_id, date.today(), refund_amount, reason)
    )
    
    # Upgrade Logic if a Confirmed ticket was cancelled
    if current_status == "Confirmed":
        # Upgrade oldest RAC to Confirmed
        cursor.execute("SELECT booking_id, pnr FROM bookings WHERE schedule_id = %s AND status = 'RAC' ORDER BY booking_id ASC LIMIT 1", (schedule_id,))
        rac_ticket = cursor.fetchone()
        
        if rac_ticket:
            cursor.execute("UPDATE bookings SET status = 'Confirmed' WHERE booking_id = %s", (rac_ticket[0],))
            print(f"Auto-Upgrade: PNR {rac_ticket[1]} upgraded from RAC to Confirmed.")
            
            # Upgrade oldest WL to RAC
            cursor.execute("SELECT booking_id, pnr FROM bookings WHERE schedule_id = %s AND status = 'WL' ORDER BY booking_id ASC LIMIT 1", (schedule_id,))
            wl_ticket = cursor.fetchone()
            if wl_ticket:
                cursor.execute("UPDATE bookings SET status = 'RAC' WHERE booking_id = %s", (wl_ticket[0],))
                print(f"Auto-Upgrade: PNR {wl_ticket[1]} upgraded from WL to RAC.")
        else:
            # Free up a booked seat if no RAC tickets exist
            cursor.execute("SELECT seat_id FROM seats WHERE schedule_id = %s AND status = 'Booked' LIMIT 1", (schedule_id,))
            freed_seat = cursor.fetchone()
            if freed_seat:
                cursor.execute("UPDATE seats SET status = 'Available' WHERE seat_id = %s", (freed_seat[0],))
                
    conn.commit()
    print(f"\nTicket {pnr} Cancelled. Refund Amount: Rs. {refund_amount:.2f}")
    cursor.close()
    conn.close()

#5.View Booking History & Reports
def view_history():
    conn = get_connection()
    cursor = conn.cursor()
    
    user_id = int(input("Enter User ID to view history: "))
    cursor.execute("SELECT pnr, schedule_id, booking_date, total_amount, status FROM bookings WHERE user_id = %s", (user_id,))
    records = cursor.fetchall()
    
    print("\n--- BOOKING HISTORY ---")
    if not records:
        print("No bookings found.")
    else:
        for r in records:
            print(f"PNR: {r[0]} | Schedule ID: {r[1]} | Date: {r[2]} | Amount: Rs.{r[3]} | Status: {r[4]}")
            
    cursor.close()
    conn.close()
def main():
    while True:
        print("\n====================================")
        print("     TRAIN RESERVATION SYSTEM       ")
        print("====================================")
        print("1. Search Trains")
        print("2. Check Seat Availability")
        print("3. Book Ticket")
        print("4. Cancel Ticket")
        print("5. View Booking History")
        print("6. Exit")
        
        choice = input("Enter your choice (1-6): ")
        
        if choice == '1':
            search_trains()
        elif choice == '2':
            check_seats()
        elif choice == '3':
            book_ticket()
        elif choice == '4':
            cancel_ticket()
        elif choice == '5':
            view_history()
        elif choice == '6':
            print("Thank you for using the Train Reservation System!")
            break
        else:
            print("Invalid choice. Please enter a number between 1 and 6.")

if __name__ == "__main__":
    main()
