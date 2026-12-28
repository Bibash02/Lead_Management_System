from django.contrib.auth.models import Group
from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver
from .models import User
from .roles import ROLE_GROUP_NAMES

def sync_user_role_group(user):
    group_name = ROLE_GROUP_NAMES.get(user.role)
    role_groups = Group.objects.filter(name__in=ROLE_GROUP_NAMES.values())

    if group_name is None:
        user.groups.remove(*role_groups)
        return

    role_group, _ = Group.objects.get_or_create(name=group_name)
    user.groups.remove(*role_groups.exclude(pk=role_group.pk))
    user.groups.add(role_group)


@receiver(post_save, sender=User)
def assign_user_role_group(sender, instance, **kwargs):
    sync_user_role_group(instance)


@receiver(post_migrate)
def create_role_groups(sender, **kwargs):
    if sender.label != 'accounts':
        return

    for group_name in ROLE_GROUP_NAMES.values():
        Group.objects.get_or_create(name=group_name)

    for user in User.objects.all().iterator():
        sync_user_role_group(user)
