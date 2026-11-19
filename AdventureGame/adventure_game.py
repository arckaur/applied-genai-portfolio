def ask_choice(prompt, valid_choices):
    while True:
        choice = input(prompt).strip().lower()
        if choice in valid_choices:
            return choice
        else:
            print(f"Invalid choice. Please choose from: {', '.join(valid_choices)}")
def play_game():
    name = input("Enter your name: ").strip()
    print(f"Welcome, {name}, to the Adventure Game!")
    
    while True:
        path = ask_choice("You are at a crossroad. Where do you want to go? (forest/cave): ", ["forest", "cave"])
        if path == "forest":
            print("You venture into the forest and find a treasure chest!")
            action = ask_choice("Follow the river or climb a tree? (follow/climb): ",
                ("follow", "climb"))
            if action == "follow":
                print("You follow the river and are on the way to the treasure. Next, find the entrance to the vault!")
                play_vault()
            else:
                print("The bandits catch you while climbing the tree. Game over!")
                return
        else:
            print("You enter the cave and encounter a sleeping dragon!")
            action = ask_choice("Do you want to light a torch or continue in the dark? (torch/dark): ", ["torch", "dark"])
            if action == "torch":
                print ("The light reveals the way to the treasure! Next, find the entrance to the vault!")
                play_vault()
            else:
                print("You are trapped in the dark and you lose.Game over!")
                return
        replay = ask_choice("Do you want to play again? (yes/no): ", ["yes", "no"])
        if replay == "no":
            print("Thank you for playing! Goodbye!")
            break

def play_vault():
    has_key= False
    while True:
        vault_choice= ask_choice("You are in front of a vault. Do you want to open it or search for key? (open/search): ", ["open", "search"]) 
        if vault_choice == "search":
            if has_key:
                print("You already have the key! You can open the vault now.")
            else:
                has_key = True
                print("You found the key! Now you can open the vault.")
        elif has_key:
            print("You open the vault and find the treasure! Congratulations, you win!")
            return
        else:
            print("The vault is locked. You need a key to open it.")
        

if __name__ == "__main__":
    play_game()
                    