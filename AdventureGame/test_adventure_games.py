import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from adventure_game import play_game, ask_choice, play_vault

class TestAdventureGame(unittest.TestCase):
    def test_climbing_tree_ends_game_without_replay(self):
        output = StringIO()
        with patch("builtins.input", side_effect=["Archana","forest","climb"]) as mock_input:
            with redirect_stdout(output):
                play_game()
        self.assertIn("The bandits catch you while climbing the tree. Game over!", output.getvalue())
        self.assertEqual(mock_input.call_count, 3)  
    
    def test_cave_dark_ends_game_without_replay(self):
        output = StringIO()
        with patch ("builtins.input", side_effect=["Archana","cave","dark"]) as mock_input:
            with redirect_stdout(output):
                play_game()
        self.assertIn("You are trapped in the dark and you lose.Game over!", output.getvalue())
        self.assertEqual(mock_input.call_count, 3)

    def test_cave_torch_opening_vault_wins_game(self):
        output = StringIO()
        with patch("builtins.input", side_effect = ["Archana","cave","torch","open","search","open","no"]) as mock_input:
            with redirect_stdout(output):
                play_game()
        self.assertIn("Thank you for playing! Goodbye!", output.getvalue())
        self.assertEqual(mock_input.call_count, 7)
        story = output.getvalue()
        locked_at = story.index("The vault is locked. You need a key to open it.")
        key_found_at = story.index("You found the key! Now you can open the vault.")
        opened_at = story.index("You open the vault and find the treasure! Congratulations, you win!")
        self.assertTrue(locked_at < key_found_at < opened_at)
        self.assertIn("play again", mock_input.call_args.args[0].lower())
    
    def test_replay_resets_vault_value(self):
        output= StringIO()
        with patch("builtins.input", side_effect = ["Archana",
        "forest", "follow", "search", "open", "yes",  # Win and replay
        "cave", "torch", "open", "search", "open", "no"  # Try the vault again
        ]) as mock_input:
            with redirect_stdout(output):
                play_game()
        story = output.getvalue()
        search_at = story.index("You found the key! Now you can open the vault.")
        opened_at = story.index("You open the vault and find the treasure! Congratulations, you win!")
        opened_after_replay_at = story.index("The vault is locked. You need a key to open it.")
        search_after_replay_at = story.rindex("You found the key! Now you can open the vault.")
        opened_with_key_after_replay_at = story.rindex("You open the vault and find the treasure! Congratulations, you win!")
        
        self.assertTrue(search_at < opened_at < opened_after_replay_at < search_after_replay_at < opened_with_key_after_replay_at)
        self.assertEqual(mock_input.call_count, 12)
        self.assertEqual(output.getvalue().count("You found the key! Now you can open the vault."), 2)
        self.assertEqual(output.getvalue().count("You open the vault and find the treasure! Congratulations, you win!"), 2)
        self.assertIn("play again", mock_input.call_args.args[0].lower())
        self.assertIn("Thank you for playing! Goodbye!", output.getvalue())
        self.assertEqual(output.getvalue().count("The vault is locked. You need a key to open it."),1)
        
        prompts = [call.args[0] for call in mock_input.call_args_list]
        self.assertEqual(prompts.count("Enter your name: "), 1)
        replay_positions = [i for i, prompt in enumerate(prompts) if "play again" in prompt.lower()]
        self.assertEqual(replay_positions, [5, 11])
    
    def test_ask_choice_retries_normalizes_input(self):
        outputs = StringIO()
        prompt = "Do you want to light a torch or continue in the dark? (torch/dark): "
        with patch("builtins.input", side_effect = ["jump","  TORCH  "]) as mock_input:
            with redirect_stdout(outputs):
                choice = ask_choice(prompt, ["torch", "dark"])
        self.assertEqual("torch", choice)
        self.assertIn("Invalid choice. Please choose from: torch, dark", outputs.getvalue())
        prompts = [call.args[0] for call in mock_input.call_args_list]
        self.assertEqual(prompts, [prompt, prompt])
    
    def test_searching_twice_keeps_vault_key(self):
        output= StringIO()
        with patch("builtins.input", side_effect=["search","search","open"]) as mock_input:
            with redirect_stdout(output):
                play_vault()
        story = output.getvalue()
        search_without_key_at = story.index("You found the key! Now you can open the vault.")
        search_with_key_at = story.index("You already have the key! You can open the vault now.")
        opened_at = story.index("You open the vault and find the treasure! Congratulations, you win!")
        self.assertTrue(search_without_key_at < search_with_key_at < opened_at)
        self.assertEqual(mock_input.call_count, 3)
        self.assertEqual(output.getvalue().count("You found the key! Now you can open the vault."), 1)