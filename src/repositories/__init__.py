from src.interfaces import IRepository


def singleton(cls):
    return cls


def prototype(cls):
    return cls


@singleton
class UserRepository(IRepository):
    def get(self, id: int):
        return {"id": id, "name": "User"}

    def save(self, entity):
        pass


@prototype
class OrderRepository(IRepository):
    def get(self, id: int):
        return {"id": id, "product": "Order"}

    def save(self, entity):
        pass


class ProductRepository(IRepository):
    def get(self, id: int):
        return {"id": id, "name": "Product"}

    def save(self, entity):
        pass
