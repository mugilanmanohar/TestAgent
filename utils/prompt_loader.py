"""Utility to load and manage agent prompts from configuration."""

from pathlib import Path
import yaml
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class PromptLoader:
    """Loads and manages system prompts for agents."""
    
    def __init__(self, prompts_file: str = None):
        """
        Initialize prompt loader.
        
        Args:
            prompts_file: Path to the prompts YAML file
        """
        if prompts_file is None:
            # Default to prompts directory
            base_path = Path(__file__).parent.parent
            prompts_file = base_path / "prompts" / "agent_prompts.yaml"
        
        self.prompts_file = Path(prompts_file)
        self.prompts = self._load_prompts()
    
    def _load_prompts(self) -> Dict[str, Any]:
        """Load prompts from YAML file."""
        try:
            with open(self.prompts_file, 'r', encoding='utf-8') as f:
                prompts = yaml.safe_load(f)
                logger.info(f"Loaded agent prompts from {self.prompts_file}")
                return prompts
        except FileNotFoundError:
            logger.warning(f"Prompts file not found: {self.prompts_file}")
            return {}
        except yaml.YAMLError as e:
            logger.error(f"Error parsing prompts YAML: {e}")
            return {}
    
    def get_system_prompt(self, agent_name: str) -> str:
        """
        Get system prompt for a specific agent.
        
        Args:
            agent_name: Name of the agent (e.g., 'validation_agent')
        
        Returns:
            System prompt string
        """
        agent_config = self.prompts.get(agent_name, {})
        return agent_config.get('system_prompt', '')
    
    def get_temperature(self, agent_name: str) -> float:
        """
        Get temperature setting for a specific agent.
        
        Args:
            agent_name: Name of the agent
        
        Returns:
            Temperature value (default: 0.7)
        """
        agent_config = self.prompts.get(agent_name, {})
        return agent_config.get('temperature', 0.7)
    
    def get_max_tokens(self, agent_name: str) -> Optional[int]:
        """
        Get max tokens setting for a specific agent.
        
        Args:
            agent_name: Name of the agent
        
        Returns:
            Max tokens or None
        """
        agent_config = self.prompts.get(agent_name, {})
        return agent_config.get('max_tokens')
    
    def get_model(self, agent_name: str) -> str:
        """
        Get model setting for a specific agent.
        
        Args:
            agent_name: Name of the agent
        
        Returns:
            Model name (default from common settings)
        """
        agent_config = self.prompts.get(agent_name, {})
        if 'model' in agent_config:
            return agent_config['model']
        
        # Fall back to common model
        common_config = self.prompts.get('common', {})
        return common_config.get('model', 'gpt-4-turbo-preview')
    
    def get_agent_config(self, agent_name: str) -> Dict[str, Any]:
        """
        Get full configuration for a specific agent.
        
        Args:
            agent_name: Name of the agent
        
        Returns:
            Dictionary with system_prompt, temperature, max_tokens, model
        """
        return {
            'system_prompt': self.get_system_prompt(agent_name),
            'temperature': self.get_temperature(agent_name),
            'max_tokens': self.get_max_tokens(agent_name),
            'model': self.get_model(agent_name)
        }
    
    def is_feature_enabled(self, feature_name: str) -> bool:
        """
        Check if a feature flag is enabled.
        
        Args:
            feature_name: Name of the feature
        
        Returns:
            True if enabled, False otherwise
        """
        features = self.prompts.get('features', {})
        return features.get(feature_name, True)
    
    def get_common_setting(self, setting_name: str, default: Any = None) -> Any:
        """
        Get a common setting value.
        
        Args:
            setting_name: Name of the setting
            default: Default value if setting not found
        
        Returns:
            Setting value or default
        """
        common = self.prompts.get('common', {})
        return common.get(setting_name, default)
    
    def reload_prompts(self):
        """Reload prompts from file (useful for hot-reloading)."""
        self.prompts = self._load_prompts()
        logger.info("Prompts reloaded")


# Global prompt loader instance
_prompt_loader = None

def get_prompt_loader() -> PromptLoader:
    """Get singleton prompt loader instance."""
    global _prompt_loader
    if _prompt_loader is None:
        _prompt_loader = PromptLoader()
    return _prompt_loader
