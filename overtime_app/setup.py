import frappe

def after_install():
    create_salary_component()

def create_salary_component():
    if not frappe.db.exists("Salary Component", "Overtime"):
        # We create it as an Earning component
        sc = frappe.get_doc({
            "doctype": "Salary Component",
            "salary_component": "Overtime",
            "type": "Earning",
            "is_tax_applicable": 1,
            "description": "Auto-created for Overtime App"
        })
        sc.insert(ignore_permissions=True)