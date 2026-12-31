from django.core.mail import send_mail
from django.conf import settings

def send_lead_assignment_email(lead):
    if not lead.assigned_to:
        return

    recipient_email = lead.assigned_to.email
    if not recipient_email:
        return
    subject = "New Lead Assignment"
    message = f"""
                Hello {lead.assigned_to.username},
                You have been assigned a new Lead.
                Lead Details:
                Name: {lead.name}
                Email: {lead.email}
                Phone: {lead.phone}
                Company: {lead.company}
                Status: {lead.status}
            """

    send_mail(
        subject = subject,
        message = message,
        from_email = settings.DEFAULT_FROM_EMAIL,
        recipient_list = [recipient_email],
        fail_silently = False,
    )
    