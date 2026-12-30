from .models import User

ROLE_GROUP_NAMES = {
    role: role.value.rsplit('_', 1)[-1]
    for role in User.Role
}

def user_has_role_group(user, role):
    group_name = ROLE_GROUP_NAMES.get(role)
    return (
        user.is_authenticated
        and group_name is not None
        and user.groups.filter(name=group_name).exists()
    )
