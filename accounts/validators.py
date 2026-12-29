import re
from django.core.exceptions import ValidationError

PHONE_FORMAT_RE = re.compile(r'^\+?[0-9(][0-9 ()-]*[0-9)]?$')

def validate_phone(value):
    if not value:
        return

    if not PHONE_FORMAT_RE.fullmatch(value):
        raise ValidationError(
            'Enter a valid phone number containing digits, spaces, parentheses, '
            'hyphens, and an optional leading +.'
        )

    if value.count('(') != value.count(')'):
        raise ValidationError('Phone number parentheses must be balanced.')

    digit_count = sum(character.isdigit() for character in value)
    if digit_count < 7 or digit_count > 15:
        raise ValidationError('Phone number must contain between 7 and 15 digits.')
