from src.interfaces import ILogger, IService
from src.repositories import UserRepository, OrderRepository


def inject(func):
    return func


def singleton(cls):
    return cls


class ConsoleLogger(ILogger):
    def log(self, message: str):
        print(f"[LOG] {message}")


@singleton
class UserService:
    def __init__(self, user_repo: UserRepository, logger: ILogger):
        self.user_repo = user_repo
        self.logger = logger

    def get_user(self, user_id: int):
        return self.user_repo.get(user_id)


class OrderService:
    order_repo: OrderRepository
    logger: ILogger

    def __init__(self):
        pass

    def process_order(self, order_id: int):
        return self.order_repo.get(order_id)


@inject
class PaymentService:
    def __init__(self, logger: ILogger):
        self.logger = logger

    def process_payment(self, amount: float):
        self.logger.log(f"Processing payment: {amount}")
        return {"status": "success", "amount": amount}


@singleton
class AppService:
    def __init__(self, user_service: UserService, payment_service: PaymentService):
        self.user_service = user_service
        self.payment_service = payment_service

    def run(self):
        user = self.user_service.get_user(1)
        self.payment_service.process_payment(100.0)
        return user


class CircularA:
    def __init__(self, b: 'CircularB'):
        self.b = b


class CircularB:
    def __init__(self, a: CircularA):
        self.a = a


class UnusedService:
    def __init__(self, logger: ILogger):
        self.logger = logger
