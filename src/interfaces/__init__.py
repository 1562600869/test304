from abc import ABC, abstractmethod
from typing import Protocol


class IRepository(ABC):
    @abstractmethod
    def get(self, id: int):
        pass

    @abstractmethod
    def save(self, entity):
        pass


class IService(Protocol):
    def process(self, data: dict) -> dict:
        ...


class ILogger(ABC):
    @abstractmethod
    def log(self, message: str):
        pass
