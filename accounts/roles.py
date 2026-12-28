from .models import User

ROLE_GROUP_NAMES = {
    User.Role.ADMIN: 'admin',
    User.Role.SALES_MANAGER: 'manager',
    User.Role.SALES_EXECUTIVE: 'executive',
}

def user_has_role_group(user, role):
    group_name = ROLE_GROUP_NAMES.get(role)
    return (
        user.is_authenticated
        and group_name is not None
        and user.groups.filter(name=group_name).exists()
    )
