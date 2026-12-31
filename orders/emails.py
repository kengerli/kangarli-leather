from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings

def send_premium_invoice(order):
    """
    Takes a completed order and sends a beautiful invoice to the customer.
    """
    # 1. Form the email subject (what the customer sees before opening)
    subject = f'Kangarli Leather - Receipt for Order #{order.id}'
    
    # 2. Plain text (in case the customer's email blocks HTML and images)
    text_content = f'Howdy {order.first_name}! Your order #{order.id} is confirmed. Total: {order.get_total_with_delivery()} AZN.'
    
    # 3. Most important: convert our beautiful HTML template to text,
    # passing the specific order data to it (so the name and price are substituted)
    html_content = render_to_string('orders/email/invoice.html', {'order': order})
    
    # 4. Pack everything into one envelope (Subject, Text, From, To)
    msg = EmailMultiAlternatives(
        subject=subject, 
        body=text_content, 
        from_email=settings.DEFAULT_FROM_EMAIL, 
        to=[order.email]
    )
    
    # 5. Attach our HTML version to the email
    msg.attach_alternative(html_content, "text/html")
    
    # 6. Send it!
    msg.send()


def send_care_followup(order):
    """
    Gentle follow-up a week after delivery: how to care for your leather,
    with a link to the Care Guide. One message, no marketing pressure.
    """
    care_url = f"{settings.PUBLIC_SITE_URL.rstrip('/')}/care/"
    subject = 'Caring for your Kangarli leather'

    text_content = (
        f'Howdy {order.first_name},\n\n'
        f'Your leather has been with you for a week now — just enough time '
        f'for it to start becoming truly yours.\n\n'
        f'A few quiet words of advice: keep it away from direct sun, let it '
        f'breathe, and feed it with a leather conditioner every few months. '
        f'Every mark it earns along the way is part of its story.\n\n'
        f'Our full Care Guide: {care_url}\n\n'
        f'Happy Trails,\nThe Kangarli Leather Team'
    )

    html_content = render_to_string('orders/email/care_followup.html', {
        'order': order,
        'care_url': care_url,
    })

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[order.email],
    )
    msg.attach_alternative(html_content, 'text/html')
    msg.send()