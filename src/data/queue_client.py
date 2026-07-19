import uuid
import threading
from typing import Any, Dict, Optional

class QueueMessage:
    def __init__(self, message_id: str, payload: Dict[str, Any]):
        self.message_id = message_id
        self.payload = payload
        self.retry_count = 0

class QueueClient:
    """
    Broker-agnostic wrapper. Currently backed by an in-memory mock for testing.
    In a real environment, this would wrap a Redis/Celery/RabbitMQ client.
    """
    def __init__(self):
        self._queues: Dict[str, list[QueueMessage]] = {}
        self._in_flight: Dict[str, QueueMessage] = {}
        self._status: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def enqueue(self, queue_name: str, payload: Dict[str, Any]) -> str:
        with self._lock:
            if queue_name not in self._queues:
                self._queues[queue_name] = []
            
            message_id = str(uuid.uuid4())
            msg = QueueMessage(message_id, payload)
            self._queues[queue_name].append(msg)
            self._status[message_id] = {"status": "queued", "booking_id": None}
            return message_id

    def dequeue(self, queue_name: str) -> Optional[QueueMessage]:
        with self._lock:
            if queue_name not in self._queues or not self._queues[queue_name]:
                return None
                
            msg = self._queues[queue_name].pop(0)
            self._in_flight[msg.message_id] = msg
            self._status[msg.message_id]["status"] = "processing"
            return msg

    def ack(self, message_id: str) -> bool:
        with self._lock:
            if message_id in self._in_flight:
                del self._in_flight[message_id]
                return True
            return False

    def nack_and_requeue(self, queue_name: str, message_id: str):
        with self._lock:
            if message_id in self._in_flight:
                msg = self._in_flight.pop(message_id)
                msg.retry_count += 1
                self._queues[queue_name].insert(0, msg)
                self._status[message_id]["status"] = "queued"

    def set_status(self, message_id: str, status: str, booking_id: Optional[str] = None):
        with self._lock:
            if message_id in self._status:
                self._status[message_id]["status"] = status
                if booking_id:
                    self._status[message_id]["booking_id"] = booking_id

    def get_status(self, message_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._status.get(message_id)

    def get_depth(self, queue_name: str) -> int:
        with self._lock:
            return len(self._queues.get(queue_name, []))

    def get_total_depth(self) -> int:
        with self._lock:
            return sum(len(q) for q in self._queues.values())

# Global singleton
queue_client_instance = QueueClient()
