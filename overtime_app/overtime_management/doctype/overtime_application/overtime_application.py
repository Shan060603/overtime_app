import frappe
from frappe.model.document import Document
from frappe.utils import flt, time_diff_in_hours

class OvertimeApplication(Document):
    def validate(self):
        if self.docstatus == 1 and self.status != "Approved":
            frappe.throw("Only 'Approved' applications can be submitted.")
        self.calculate_amount()

    def on_submit(self):
        if self.status == "Approved":
            self.create_additional_salary()

    def calculate_amount(self):
        # 1. Fetch the Daily Rate from Salary Structure Assignment
        base_pay = frappe.db.get_value("Salary Structure Assignment", 
                                      {"employee": self.employee, "docstatus": 1}, 
                                      "base")
        if not base_pay:
            frappe.throw(f"No active Salary Structure Assignment found for {self.employee}")

        # 2. Logic for Daily-Paid Employee:
        # (Daily Rate / 8 hours) = Hourly Rate
        # Hourly Rate * OT Hours * Multiplier = Total Pay
        
        daily_rate = flt(base_pay)
        hourly_rate = daily_rate / 8
        multiplier = 1.25 
        
        # Calculating the final amount
        self.total_pay = flt(self.overtime_hours) * hourly_rate * multiplier

    def create_additional_salary(self):
        existing = frappe.db.exists("Additional Salary", {
            "ref_doctype": "Overtime Application",
            "ref_docname": self.name,
            "docstatus": ["!=", 2]
        })

        if not existing:
            add_sal = frappe.get_doc({
                "doctype": "Additional Salary",
                "employee": self.employee,
                "salary_component": "Overtime", # Make sure this component exists!
                "payroll_date": self.date,
                "amount": self.total_pay,
                "ref_doctype": "Overtime Application",
                "ref_docname": self.name,
                "overwrite_salary_structure_amount": 0
            })
            add_sal.insert(ignore_permissions=True)
            add_sal.submit()
    
    def on_cancel(self):
        add_sal_list = frappe.get_all("Additional Salary", filters={
            "ref_doctype": "Overtime Application",
            "ref_docname": self.name,
            "docstatus": 1
        })
        for entry in add_sal_list:
            frappe.get_doc("Additional Salary", entry.name).cancel()

# --- HOOKED FUNCTION (Must be outside the class) ---

def generate_ot_claim(doc, method):
    # 1. Determine standard shift hours
    standard_hours = 8.0 # Default fallback
    
    if doc.shift:
        shift_doc = frappe.get_doc("Shift Type", doc.shift)
        
        # Manually calculate shift duration if working_hours field is missing
        if shift_doc.start_time and shift_doc.end_time:
            standard_hours = time_diff_in_hours(shift_doc.end_time, shift_doc.start_time)
            # If the shift crosses midnight (e.g., 22:00 to 06:00), time_diff might be negative
            if standard_hours < 0:
                standard_hours += 24

    # 2. Check Attendance working hours
    # IMPORTANT: Attendance record must have working_hours > standard_hours
    actual_hours = flt(doc.working_hours)
    
    if actual_hours > standard_hours:
        ot_hours = actual_hours - standard_hours
        
        # Prevent duplicate applications for the same attendance record
        if not frappe.db.exists("Overtime Application", {"attendance_ref": doc.name}):
            ot_app = frappe.get_doc({
                "doctype": "Overtime Application",
                "employee": doc.employee,
                "date": doc.attendance_date,
                "attendance_ref": doc.name,
                "overtime_hours": ot_hours,
                "status": "Pending"
            })
            ot_app.insert(ignore_permissions=True)
            # This message will pop up when you hit 'Submit' on Attendance
            frappe.msgprint(f"Overtime Application created: {ot_hours} hours.")
    else:
        # Debug message to see why it's skipping (remove after testing)
        frappe.logger().info(f"OT Skip: Actual {actual_hours} <= Standard {standard_hours}")	
