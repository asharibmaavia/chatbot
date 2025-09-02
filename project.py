import pygame
import sys
import threading
import time
import sqlite3
from openai import OpenAI
import pyttsx3
import speech_recognition as sr
import datetime
from pygame import gfxdraw
import math

# Initialize PyGame
pygame.init()

# Screen dimensions
WIDTH, HEIGHT = 800, 700
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Voice Assistant Chatbot")

# Colors
BACKGROUND = (18, 22, 32)
FOREGROUND = (250, 250, 250)
PRIMARY = (160, 85, 220)
ACCENT = (60, 150, 255)
SECONDARY_BG = (30, 30, 40)
USER_MSG_BG = (160, 85, 220)
ASSISTANT_MSG_BG = (40, 40, 50)
GLOW_COLOR = (160, 85, 220, 100)

# Fonts
title_font = pygame.font.SysFont("Arial", 36, bold=True)
subtitle_font = pygame.font.SysFont("Arial", 18)
message_font = pygame.font.SysFont("Arial", 16)
status_font = pygame.font.SysFont("Arial", 14)

# Database setup
def setup_database():
    conn = sqlite3.connect("chatbot.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_message TEXT,
            bot_reply TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

# OpenAI client setup
client = OpenAI(
    api_key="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",
    base_url="https://openrouter.ai/api/v1"
)

# Text-to-speech engine
engine = pyttsx3.init()

# Speech recognizer
recognizer = sr.Recognizer()
mic = sr.Microphone()

# Global variables
chat_messages = []
listening = False
status_message = "Press the microphone to start speaking"
last_update_time = 0

# Function to get real-time answers
def get_real_time_answer(question):
    q_lower = question.lower()
    if "time" in q_lower:
        return f"The current time is {datetime.datetime.now().strftime('%H:%M:%S')}"
    if "date" in q_lower:
        return f"Today is {datetime.datetime.now().strftime('%A, %d %B %Y')}"
    
    try:
        response = client.chat.completions.create(
            model="deepseek/deepseek-r1:free",
            messages=[{"role": "user", "content": question}]
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"I'm sorry, I encountered an error: {str(e)}"

# Function to save message to database
def save_to_database(user_message, bot_reply):
    conn = sqlite3.connect("chatbot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO conversations (user_message, bot_reply) VALUES (?, ?)", 
                  (user_message, bot_reply))
    conn.commit()
    conn.close()

# Function to load chat history
def load_chat_history():
    global chat_messages
    conn = sqlite3.connect("chatbot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_message, bot_reply FROM conversations ORDER BY timestamp DESC LIMIT 50")
    rows = cursor.fetchall()
    conn.close()
    
    chat_messages = []
    for row in reversed(rows):
        chat_messages.append({"role": "user", "content": row[0]})
        chat_messages.append({"role": "assistant", "content": row[1]})

# Function to draw rounded rectangle
def draw_rounded_rect(surface, rect, color, corner_radius):
    """Draw a rectangle with rounded corners"""
    if corner_radius < 0:
        raise ValueError(f"Corner radius {corner_radius} must be >= 0")
    
    # Draw the main rectangle
    pygame.draw.rect(surface, color, rect.inflate(-2*corner_radius, 0))
    pygame.draw.rect(surface, color, rect.inflate(0, -2*corner_radius))
    
    # Draw the circles for the corners
    pygame.draw.circle(surface, color, (rect.left+corner_radius, rect.top+corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (rect.left+corner_radius, rect.bottom-corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (rect.right-corner_radius, rect.top+corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (rect.right-corner_radius, rect.bottom-corner_radius), corner_radius)

# Function to draw gradient text
def draw_gradient_text(text, font, rect, start_color, end_color):
    """Draw text with a gradient effect"""
    text_surface = font.render(text, True, (255, 255, 255))
    gradient_surface = pygame.Surface(text_surface.get_size(), pygame.SRCALPHA)
    
    for x in range(gradient_surface.get_width()):
        # Calculate the interpolation factor
        factor = x / gradient_surface.get_width()
        # Interpolate between start and end colors
        r = start_color[0] + (end_color[0] - start_color[0]) * factor
        g = start_color[1] + (end_color[1] - start_color[1]) * factor
        b = start_color[2] + (end_color[2] - start_color[2]) * factor
        # Draw a vertical line with the interpolated color
        pygame.draw.line(gradient_surface, (r, g, b, 255), (x, 0), (x, gradient_surface.get_height()))
    
    # Apply the text as a mask
    gradient_surface.blit(text_surface, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    screen.blit(gradient_surface, rect)

# Function to draw the microphone button with glow effect
def draw_microphone_button(x, y, radius, is_listening):
    # Draw glow effect if listening
    if is_listening:
        for r in range(radius + 10, radius + 30, 5):
            alpha = 150 - (r - radius) * 5
            if alpha < 0:
                alpha = 0
            s = pygame.Surface((r*2, r*2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*PRIMARY, alpha), (r, r), r)
            screen.blit(s, (x - r, y - r))
    
    # Draw the microphone button
    pygame.draw.circle(screen, PRIMARY, (x, y), radius)
    pygame.draw.circle(screen, (200, 200, 200), (x, y), radius, 2)
    
    # Draw microphone icon
    mic_text = subtitle_font.render("🎤", True, FOREGROUND)
    screen.blit(mic_text, (x - mic_text.get_width() // 2, y - mic_text.get_height() // 2))

# Main function
def main():
    global listening, status_message, last_update_time
    
    # Setup database
    setup_database()
    load_chat_history()
    
    # Animation variables
    glow_alpha = 0
    glow_direction = 1
    
    # Main game loop
    clock = pygame.time.Clock()
    running = True
    
    while running:
        current_time = time.time()
        
        # Handle events
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                # Check if microphone button is clicked
                mouse_x, mouse_y = pygame.mouse.get_pos()
                mic_x, mic_y = WIDTH // 2, HEIGHT - 150
                mic_radius = 40
                
                distance = math.sqrt((mouse_x - mic_x) ** 2 + (mouse_y - mic_y) ** 2)
                if distance <= mic_radius and not listening:
                    listening = True
                    # Start voice processing in a separate thread
                    threading.Thread(target=process_voice_input).start()
        
        # Update glow animation
        glow_alpha += glow_direction * 2
        if glow_alpha >= 150:
            glow_alpha = 150
            glow_direction = -1
        elif glow_alpha <= 0:
            glow_alpha = 0
            glow_direction = 1
        
        # Draw background
        screen.fill(BACKGROUND)
        
        # Draw title with gradient
        title_rect = pygame.Rect(0, 30, WIDTH, 50)
        draw_gradient_text("Voice Assistant", title_font, title_rect, PRIMARY, ACCENT)
        
        # Draw subtitle
        subtitle_text = subtitle_font.render("Tap the microphone and start speaking", True, (180, 180, 180))
        screen.blit(subtitle_text, (WIDTH // 2 - subtitle_text.get_width() // 2, 90))
        
        # Draw chat history container
        chat_rect = pygame.Rect(50, 130, WIDTH - 100, HEIGHT - 350)
        pygame.draw.rect(screen, (30, 30, 40), chat_rect, border_radius=15)
        pygame.draw.rect(screen, (60, 60, 70), chat_rect, width=2, border_radius=15)
        
        # Draw chat messages
        y_offset = chat_rect.bottom - 20
        for msg in reversed(chat_messages):
            if msg["role"] == "user":
                color = USER_MSG_BG
                align = "right"
                x_pos = chat_rect.right - 20
            else:
                color = ASSISTANT_MSG_BG
                align = "left"
                x_pos = chat_rect.left + 20
            
            # Wrap text
            words = msg["content"].split(' ')
            lines = []
            current_line = []
            
            for word in words:
                test_line = ' '.join(current_line + [word])
                test_width = message_font.size(test_line)[0]
                
                if test_width < chat_rect.width - 40:
                    current_line.append(word)
                else:
                    lines.append(' '.join(current_line))
                    current_line = [word]
            
            if current_line:
                lines.append(' '.join(current_line))
            
            # Draw message bubbles
            for line in reversed(lines):
                text_surface = message_font.render(line, True, FOREGROUND)
                text_width = text_surface.get_width() + 20
                text_height = text_surface.get_height() + 15
                
                if align == "right":
                    bubble_rect = pygame.Rect(x_pos - text_width, y_offset - text_height, text_width, text_height)
                else:
                    bubble_rect = pygame.Rect(x_pos, y_offset - text_height, text_width, text_height)
                
                draw_rounded_rect(screen, bubble_rect, color, 15)
                screen.blit(text_surface, (bubble_rect.x + 10, bubble_rect.y + 7))
                
                y_offset -= text_height + 5
            
            y_offset -= 10  # Add spacing between messages
            
            # Stop if we've reached the top of the chat container
            if y_offset < chat_rect.top + 10:
                break
        
        # Draw microphone button
        draw_microphone_button(WIDTH // 2, HEIGHT - 150, 40, listening)
        
        # Draw status message
        status_text = status_font.render(status_message, True, (180, 180, 180))
        screen.blit(status_text, (WIDTH // 2 - status_text.get_width() // 2, HEIGHT - 80))
        
        # Update display
        pygame.display.flip()
        clock.tick(60)
        
        # Update chat history periodically
        if current_time - last_update_time > 2:  # Update every 2 seconds
            load_chat_history()
            last_update_time = current_time
    
    pygame.quit()
    sys.exit()

# Function to handle voice input and processing
def process_voice_input():
    global listening, status_message
    
    with mic as source:
        status_message = "Adjusting for ambient noise..."
        recognizer.adjust_for_ambient_noise(source)
        status_message = "Listening..."
        audio = recognizer.listen(source)
    
    try:
        user_input = recognizer.recognize_google(audio)
        status_message = "Processing..."
        
        # Add user message to chat
        chat_messages.append({"role": "user", "content": user_input})
        
        # Get AI response
        bot_response = get_real_time_answer(user_input)
        
        # Add bot response to chat
        chat_messages.append({"role": "assistant", "content": bot_response})
        
        # Save to database
        save_to_database(user_input, bot_response)
        
        # Speak the response
        engine.say(bot_response)
        engine.runAndWait()
        
        status_message = "Press the microphone to speak again"
        
    except sr.UnknownValueError:
        status_message = "Sorry, I didn't catch that. Please try again."
    except sr.RequestError:
        status_message = "Speech service unavailable. Please check your connection."
    except Exception as e:
        status_message = f"An error occurred: {str(e)}"
    
    listening = False

if __name__ == "__main__":
    main()