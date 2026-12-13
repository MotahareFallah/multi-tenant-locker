from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_tenants.utils import schema_context

from accounts.phone import normalize_phone_number
from lockers.models import Compartment, CompartmentSize, Locker
from organizations.models import Organization
from organizations.services import create_organization_with_admin
from parcels.models import Parcel, ParcelStatus
from parcels.services import create_parcel, deposit_parcel, issue_pickup_code

User = get_user_model()

SMALL, MEDIUM, LARGE = (
    CompartmentSize.SMALL,
    CompartmentSize.MEDIUM,
    CompartmentSize.LARGE,
)

LOCKERS = [
    ("north-1", "North Station", "1 North Street", [SMALL, SMALL, MEDIUM, MEDIUM, LARGE]),
    ("campus-2", "Campus Library", "Library Road", [SMALL, MEDIUM, LARGE]),
]


class Command(BaseCommand):
    help = (
        "Create demo data for trying the API and the web pages: an organization, "
        "two lockers and three parcels. For development only. One pickup code is "
        "printed, once."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--phone",
            required=True,
            help="Your mobile number: the demo admin and the recipient of the parcels.",
        )
        parser.add_argument("--slug", default="demo")
        parser.add_argument(
            "--force", action="store_true", help="Run even when DEBUG is off."
        )

    def handle(self, *args, phone, slug, force, **options):
        if not (settings.DEBUG or force):
            raise CommandError(
                "Demo data is for development and DEBUG is off. Use --force to run anyway."
            )
        try:
            phone = normalize_phone_number(phone)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc

        organization = Organization.objects.filter(slug=slug).first()
        if organization is None:
            organization = create_organization_with_admin(
                name="Demo Co", slug=slug, admin_phone=phone
            )
            self.stdout.write(f"Created organization '{slug}'.")

        with schema_context(organization.schema_name):
            if Parcel.objects.exists():
                self.stdout.write(
                    f"Organization '{slug}' already has parcels; nothing changed."
                )
                return

        actor = User.objects.filter(phone_number=phone).first()
        if actor is None:
            raise CommandError(f"No user with the number {phone}.")

        with schema_context(organization.schema_name), transaction.atomic():
            lockers = {}
            for code, name, address, sizes in LOCKERS:
                locker, _ = Locker.objects.get_or_create(
                    code=code, defaults={"name": name, "address": address}
                )
                for number, size in enumerate(sizes, start=1):
                    Compartment.objects.get_or_create(
                        locker=locker, number=number, defaults={"size": size}
                    )
                lockers[code] = locker

            created = create_parcel(
                locker=lockers["north-1"], recipient_phone=phone, size=SMALL, actor=actor
            )
            stored = create_parcel(
                locker=lockers["north-1"], recipient_phone=phone, size=MEDIUM, actor=actor
            )
            deposit_parcel(stored.pk, actor=actor)
            ready = create_parcel(
                locker=lockers["campus-2"], recipient_phone=phone, size=LARGE, actor=actor
            )
            deposit_parcel(ready.pk, actor=actor)
            code = issue_pickup_code(ready.pk, actor=actor)

        self.stdout.write(f"Demo data is ready in organization '{slug}'.")
        self.stdout.write(
            f"Sign in as {phone}; the one-time code is printed in the server log."
        )
        self.stdout.write(f"  Staff panel:     http://127.0.0.1:8080/staff/?org={slug}")
        self.stdout.write(f"  Customer portal: http://127.0.0.1:8080/?org={slug}")
        self.stdout.write("Parcels:")
        self.stdout.write(f"  {ParcelStatus.CREATED}: {created.tracking_code}")
        self.stdout.write(f"  {ParcelStatus.STORED}: {stored.tracking_code}")
        self.stdout.write(
            f"  {ParcelStatus.READY_FOR_PICKUP}: {ready.tracking_code}, "
            f"pickup code {code} (shown only once)"
        )
