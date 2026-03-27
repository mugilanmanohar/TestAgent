"""Base agent class for all agents."""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import logging
from openai import OpenAI
import os
from utils.prompt_loader import get_prompt_loader

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Base class for all agents in the system."""
    
    def __init__(
        self,
        name: str,
        description: str,
        agent_key: str = None,  # Key to lookup prompts (e.g., 'validation_agent')
        openai_api_key: Optional[str] = None,
        model: str = None,
        use_prompts: bool = True  # Whether to use prompt configuration
    ):
        """Initialize base agent."""
        self.name = name
        self.description = description
        self.agent_key = agent_key or name.lower().replace(' ', '_')
        self.use_prompts = use_prompts
        
        # Load prompt configuration
        self.prompt_loader = get_prompt_loader() if use_prompts else None
        
        # Get model from prompts or use default
        if model is None and self.prompt_loader:
            model = self.prompt_loader.get_model(self.agent_key)
        self.model = model or "gpt-4-turbo-preview"
        
        # Initialize OpenAI client
        api_key = openai_api_key or os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise ValueError("OpenAI API key not provided")
        
        self.client = OpenAI(api_key=api_key, timeout=60.0)
        
        logger.info(f"Initialized agent: {self.name} (model: {self.model})")
    
    @abstractmethod
    def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute the agent's primary task."""
        pass
    
    def get_system_prompt(self, custom_prompt: str = None) -> str:
        """
        Get system prompt for this agent.
        
        Args:
            custom_prompt: Override prompt (if None, uses config)
        
        Returns:
            System prompt string
        """
        if custom_prompt:
            return custom_prompt
        
        if self.prompt_loader:
            return self.prompt_loader.get_system_prompt(self.agent_key)
        
        return f"You are {self.name}. {self.description}"
    
    def generate_completion(
        self,
        user_prompt: str,
        system_prompt: str = None,
        temperature: float = None,
        max_tokens: Optional[int] = None
    ) -> str:
        """
        Generate completion using OpenAI.
        
        Args:
            user_prompt: The user message/prompt
            system_prompt: System prompt (if None, uses config)
            temperature: Sampling temperature (if None, uses config)
            max_tokens: Max tokens (if None, uses config)
        
        Returns:
            Generated text response
        """
        # Get system prompt from config if not provided
        if system_prompt is None:
            system_prompt = self.get_system_prompt()
        
        # Get temperature from config if not provided
        if temperature is None and self.prompt_loader:
            temperature = self.prompt_loader.get_temperature(self.agent_key)
        temperature = temperature or 0.7
        
        # Get max_tokens from config if not provided
        if max_tokens is None and self.prompt_loader:
            max_tokens = self.prompt_loader.get_max_tokens(self.agent_key)
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"OpenAI API error in {self.name}: {str(e)}")
            raise
    
    def log_info(self, message: str):
        """Log info message."""
        logger.info(f"[{self.name}] {message}")
    
    def log_error(self, message: str):
        """Log error message."""
        logger.error(f"[{self.name}] {message}")
    
    def log_warning(self, message: str):
        """Log warning message."""
        logger.warning(f"[{self.name}] {message}")
