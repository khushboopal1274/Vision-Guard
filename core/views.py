
import secrets
from datetime import timedelta

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.contrib.auth.hashers import make_password, check_password
from django.conf import settings
from django.utils import timezone


OTP_EXPIRY_SECONDS = 300


def clear_pending_otp(request):
    for key in [
        'pending_user_id',
        'otp_hash',
        'otp_created_at',
        'otp_attempts',
        'otp_verified',
    ]:
        request.session.pop(key, None)


def welcome(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    return render(request, 'core/welcome.html')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not email or not password or not confirm_password:
            messages.error(request, 'Please fill in all fields.')

        elif User.objects.filter(username=email).exists():
            messages.error(request, 'This email is already registered.')

        elif password != confirm_password:
            messages.error(request, 'Passwords do not match.')

        else:
            try:
                validate_password(password)

                User.objects.create_user(
                    username=email,
                    email=email,
                    password=password
                )

                messages.success(
                    request,
                    'Account created successfully. Please log in.'
                )
                return redirect('login')

            except ValidationError as error:
                for item in error.messages:
                    messages.error(request, item)

    return render(request, 'core/signup.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        user = authenticate(
            request,
            username=email,
            password=password
        )

        if user is None:
            messages.error(request, 'Incorrect email or password.')
            return render(request, 'core/login.html')

        if not user.email:
            messages.error(request, 'No email is registered for this account.')
            return render(request, 'core/login.html')

        otp = str(secrets.randbelow(900000) + 100000)

        try:
            send_mail(
                subject='Vision Guard - Login Verification OTP',
                message=(
                    f'Hello,\n\n'
                    f'Your Vision Guard login OTP is: {otp}\n\n'
                    f'This OTP expires in 5 minutes.\n'
                    f'Do not share this OTP with anyone.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )

            clear_pending_otp(request)

            request.session['pending_user_id'] = user.id
            request.session['otp_hash'] = make_password(otp)
            request.session['otp_created_at'] = timezone.now().timestamp()
            request.session['otp_attempts'] = 0

            return redirect('verify_otp')

        except Exception:
            messages.error(
                request,
                'OTP could not be sent. Please check your Gmail configuration.'
            )

    return render(request, 'core/login.html')


def verify_otp(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    user_id = request.session.get('pending_user_id')
    otp_hash = request.session.get('otp_hash')
    created_at = request.session.get('otp_created_at')

    if not user_id or not otp_hash or not created_at:
        messages.error(request, 'Please log in first.')
        return redirect('login')

    if timezone.now().timestamp() - float(created_at) > OTP_EXPIRY_SECONDS:
        clear_pending_otp(request)
        messages.error(request, 'OTP expired. Please log in again.')
        return redirect('login')

    if request.method == 'POST':
        entered_otp = request.POST.get('otp', '').strip()

        attempts = request.session.get('otp_attempts', 0)

        if attempts >= 5:
            clear_pending_otp(request)
            messages.error(
                request,
                'Too many incorrect attempts. Please log in again.'
            )
            return redirect('login')

        if check_password(entered_otp, otp_hash):
            try:
                user = User.objects.get(
                    id=user_id,
                    is_active=True
                )

                clear_pending_otp(request)
                login(request, user)

                request.session['otp_verified'] = True

                messages.success(
                    request,
                    'Gmail verification successful!'
                )
                return redirect('dashboard')

            except User.DoesNotExist:
                clear_pending_otp(request)
                messages.error(request, 'User account not found.')
                return redirect('login')

        request.session['otp_attempts'] = attempts + 1
        messages.error(request, 'Incorrect OTP. Please try again.')

    return render(request, 'core/verify_otp.html')


def resend_otp(request):
    if request.method != 'POST':
        return redirect('verify_otp')

    user_id = request.session.get('pending_user_id')

    if not user_id:
        messages.error(request, 'Please log in again.')
        return redirect('login')

    try:
        user = User.objects.get(id=user_id, is_active=True)

        otp = str(secrets.randbelow(900000) + 100000)

        send_mail(
            subject='Vision Guard - New Login OTP',
            message=(
                f'Your new Vision Guard OTP is {otp}.\n'
                f'This OTP is valid for 5 minutes.'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )

        request.session['otp_hash'] = make_password(otp)
        request.session['otp_created_at'] = timezone.now().timestamp()
        request.session['otp_attempts'] = 0

        messages.success(request, 'A new OTP has been sent to your Gmail.')

    except (User.DoesNotExist, Exception):
        messages.error(request, 'Unable to resend OTP. Please try again.')

    return redirect('verify_otp')


@login_required
def dashboard(request):
    if not request.session.get('otp_verified'):
        logout(request)
        messages.error(
            request,
            'Please complete Gmail verification before accessing Dashboard.'
        )
        return redirect('login')

    return render(request, 'core/dashboard.html')


def logout_view(request):
    logout(request)
    return redirect('welcome')
