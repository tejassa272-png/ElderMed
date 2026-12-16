"""Read-only administrator maintenance command for legacy label collisions."""
from collections import defaultdict
from sqlalchemy import select
from app.database import SessionLocal
from app.models import Medication
from app.services.catalogue import product_key


def main():
    groups = defaultdict(list)
    with SessionLocal() as db:
        for item in db.scalars(select(Medication).order_by(Medication.id)):
            groups[product_key(item.name, item.strength, item.form)].append(item)
        duplicates = [items for items in groups.values() if len(items) > 1]
        print(f'{len(duplicates)} possible duplicate label group(s). No data modified.')
        for items in duplicates:
            print('Review these separately referenced product IDs:')
            for item in items:
                print(f'  #{item.id}: {item.name} | {item.strength} | {item.form} | stock unit {item.stock_unit} | active={item.is_active}')
        print('Verify product identity and stock physically. Do not merge historical IDs automatically.')


if __name__ == '__main__':
    main()
