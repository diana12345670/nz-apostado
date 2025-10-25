
import json
import os
from typing import Dict, List, Optional
from models.bet import Bet
from datetime import datetime, timedelta


class Database:
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
        os.makedirs(self.data_dir, exist_ok=True)
        self.file_path = os.path.join(self.data_dir, 'bets.json')
        self._ensure_file()
    
    def _ensure_file(self):
        if not os.path.exists(self.file_path):
            self._save_data({
                'active_bets': {},
                'bet_history': [],
                'queues': {},
                'queue_timestamps': {}
            })
    
    def _load_data(self) -> dict:
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {'active_bets': {}, 'bet_history': [], 'queues': {}, 'queue_timestamps': {}}
    
    def _save_data(self, data: dict):
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def add_active_bet(self, bet: Bet):
        data = self._load_data()
        data['active_bets'][bet.bet_id] = bet.to_dict()
        self._save_data(data)
    
    def get_active_bet(self, bet_id: str) -> Optional[Bet]:
        data = self._load_data()
        bet_data = data['active_bets'].get(bet_id)
        return Bet.from_dict(bet_data) if bet_data else None
    
    def get_all_active_bets(self) -> Dict[str, Bet]:
        data = self._load_data()
        return {
            bet_id: Bet.from_dict(bet_data)
            for bet_id, bet_data in data['active_bets'].items()
        }
    
    def update_active_bet(self, bet: Bet):
        """Atualiza uma aposta ativa"""
        data = self._load_data()
        data['active_bets'][bet.bet_id] = bet.to_dict()
        self._save_data(data)
    
    def finish_bet(self, bet: Bet):
        """Finaliza uma aposta e move para o histórico"""
        data = self._load_data()
        if bet.bet_id in data['active_bets']:
            del data['active_bets'][bet.bet_id]
            if 'bet_history' not in data:
                data['bet_history'] = []
            data['bet_history'].append(bet.to_dict())
            self._save_data(data)
    
    def get_bet_history(self) -> List[Bet]:
        """Retorna o histórico de apostas"""
        data = self._load_data()
        return [Bet.from_dict(bet_data) for bet_data in data.get('bet_history', [])]
    
    def get_bet_by_channel(self, channel_id: int) -> Optional[Bet]:
        """Retorna uma aposta pelo ID do canal"""
        data = self._load_data()
        for bet_data in data['active_bets'].values():
            if bet_data['channel_id'] == channel_id:
                return Bet.from_dict(bet_data)
        return None
    
    def is_user_in_active_bet(self, user_id: int) -> bool:
        data = self._load_data()
        for bet_data in data['active_bets'].values():
            if bet_data['player1_id'] == user_id or bet_data['player2_id'] == user_id:
                return True
        return False
    
    def add_to_queue(self, queue_id: str, user_id: int):
        data = self._load_data()
        if queue_id not in data['queues']:
            data['queues'][queue_id] = []
        if user_id not in data['queues'][queue_id]:
            data['queues'][queue_id].append(user_id)
            if queue_id not in data.get('queue_timestamps', {}):
                data.setdefault('queue_timestamps', {})[queue_id] = {}
            data['queue_timestamps'][queue_id][str(user_id)] = datetime.now().isoformat()
        self._save_data(data)
    
    def get_queue(self, queue_id: str) -> List[int]:
        data = self._load_data()
        return data['queues'].get(queue_id, [])
    
    def remove_from_queue(self, queue_id: str, user_id: int):
        data = self._load_data()
        if queue_id in data['queues'] and user_id in data['queues'][queue_id]:
            data['queues'][queue_id].remove(user_id)
            if str(user_id) in data.get('queue_timestamps', {}).get(queue_id, {}):
                del data['queue_timestamps'][queue_id][str(user_id)]
        self._save_data(data)
    
    def remove_from_all_queues(self, user_id: int):
        data = self._load_data()
        for queue_id in list(data['queues'].keys()):
            if user_id in data['queues'][queue_id]:
                data['queues'][queue_id].remove(user_id)
                if str(user_id) in data.get('queue_timestamps', {}).get(queue_id, {}):
                    del data['queue_timestamps'][queue_id][str(user_id)]
        self._save_data(data)
    
    def get_expired_queue_players(self, timeout_minutes: int = 5) -> Dict[str, List[int]]:
        """Retorna jogadores que estão há mais de X minutos na fila"""
        data = self._load_data()
        expired = {}
        
        if 'queue_timestamps' not in data:
            return expired
        
        now = datetime.now()
        timeout_delta = timedelta(minutes=timeout_minutes)
        
        for queue_id, timestamps in data['queue_timestamps'].items():
            expired_users = []
            for user_id_str, timestamp_str in timestamps.items():
                try:
                    timestamp = datetime.fromisoformat(timestamp_str)
                    if now - timestamp > timeout_delta:
                        expired_users.append(int(user_id_str))
                except:
                    expired_users.append(int(user_id_str))
            
            if expired_users:
                expired[queue_id] = expired_users
        
        return expired
