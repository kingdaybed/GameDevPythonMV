import cv2
import mediapipe as mp
import random
import math
import time
import os
import numpy as np
import pygame
import sys

# ===========================
# Paths and Images
# ===========================
script_dir = os.path.dirname(os.path.abspath(__file__))

def load_image_safe(name, size=None):
    path = os.path.join(script_dir, name)
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        print(f"[WARNING] Could not load {name}, skipping this image.")
        return None
    if size is not None:
        img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    return img

raw_fish_names = ["fish1.png", "fish2.png", "fish4.png", "fish5.png"]
fish_images = []
fish_points = []
for idx, name in enumerate(raw_fish_names):
    img = load_image_safe(name, (250, 250))
    if img is not None:
        fish_images.append(img)
        fish_points.append(5 if idx == 0 else 1)

bonus_fish_img = load_image_safe("bonusfish.png", (500, 500))  # Bonus fish
bonus_fish_points = 10

if not fish_images:
    raise Exception("No fish images could be loaded. Game cannot run.")

net_img = load_image_safe("net.png", (400, 400))
dynamite_img = load_image_safe("dynamite.png", (180, 180))
boom_img = load_image_safe("boom.png", (400, 400))
net_scale_factor = 0.6

# ===========================
# Pygame Initialization
# ===========================
pygame.init()
pygame.mixer.init()  # Must initialize before loading sounds

# Load splash sound safely
splash_sound_path = os.path.join(script_dir, "splash.mp3")
splash_sound = pygame.mixer.Sound(splash_sound_path) if os.path.exists(splash_sound_path) else None

# Background music
bg_music_path = os.path.join(script_dir, "background_music.mp3")
if os.path.exists(bg_music_path):
    pygame.mixer.music.load(bg_music_path)
    pygame.mixer.music.set_volume(0.5)
    pygame.mixer.music.play(-1)

screen_info = pygame.display.Info()
SCREEN_WIDTH, SCREEN_HEIGHT = screen_info.current_w, screen_info.current_h
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.FULLSCREEN)
pygame.display.set_caption("Fish Hunter")
font = pygame.font.SysFont(None, 100)
button_font = pygame.font.SysFont(None, 60)
clock = pygame.time.Clock()

# ===========================
# Fade Functions
# ===========================
def fade_to_black(duration=1.0):
    fade_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    fade_surface.fill((0,0,0))
    steps = int(duration * 30)
    for i in range(steps):
        alpha = int((i/steps) * 255)
        fade_surface.set_alpha(alpha)
        screen.blit(fade_surface, (0,0))
        pygame.display.flip()
        clock.tick(30)

def fade_in_from_black(duration=1.0):
    fade_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    fade_surface.fill((0,0,0))
    steps = int(duration * 30)
    for i in range(steps):
        alpha = 255 - int((i/steps)*255)
        fade_surface.set_alpha(alpha)
        screen.blit(fade_surface, (0,0))
        pygame.display.flip()
        clock.tick(30)

# ===========================
# Menu Setup
# ===========================
def draw_buttons(buttons, mouse_pos):
    for btn in buttons:
        color = (0,255,0) if btn["rect"].collidepoint(mouse_pos) else (255,255,0)
        pygame.draw.rect(screen, color, btn["rect"])
        text_surface = button_font.render(btn["text"], True, (0,0,0))
        text_rect = text_surface.get_rect(center=btn["rect"].center)
        screen.blit(text_surface, text_rect)

buttons = [
    {"text":"Easy", "rect":pygame.Rect(0,0,300,100)},
    {"text":"Medium", "rect":pygame.Rect(0,0,300,100)},
    {"text":"Hard", "rect":pygame.Rect(0,0,300,100)}
]

# ===========================
# Helper Functions
# ===========================
def overlay_transparent(background, overlay, x, y):
    if overlay is None:
        return
    h_o, w_o = overlay.shape[:2]
    h_b, w_b = background.shape[:2]
    x1 = max(x,0); y1=max(y,0)
    x2 = min(x+w_o, w_b); y2 = min(y+h_o, h_b)
    ox1 = x1-x; oy1=y1-y; ox2=ox1+(x2-x1); oy2=oy1+(y2-y1)
    if ox2-ox1 <=0 or oy2-oy1<=0: return
    overlay_cropped = overlay[oy1:oy2, ox1:ox2]
    if overlay_cropped.shape[2]==4:
        alpha = overlay_cropped[:,:,3]/255.0
        for c in range(3):
            background[y1:y2,x1:x2,c] = (1-alpha)*background[y1:y2,x1:x2,c]+alpha*overlay_cropped[:,:,c]
    else:
        background[y1:y2,x1:x2] = overlay_cropped

def distance(x1,y1,x2,y2):
    return math.hypot(x2-x1,y2-y1)

def spawn_fish(fish_speed_range):
    spawn_edge = random.choice(['left','right','top','bottom'])
    fish_type_index = random.randint(0,len(fish_images)-1)
    left_facing = [0,1,3]
    move_right = not (fish_type_index in left_facing)
    x = y = 0
    if spawn_edge=='left':
        x=-70; y=random.randint(0,SCREEN_HEIGHT-70)
    elif spawn_edge=='right':
        x=SCREEN_WIDTH+70; y=random.randint(0,SCREEN_HEIGHT-70); move_right=not move_right
    elif spawn_edge=='top':
        x=random.randint(0,SCREEN_WIDTH-70); y=-70
    else:
        x=random.randint(0,SCREEN_WIDTH-70); y=SCREEN_HEIGHT+70
    speed_x=random.randint(fish_speed_range[0],fish_speed_range[1])
    if not move_right: speed_x*=-1
    amplitude=random.randint(10,30)
    frequency=random.uniform(0.05,0.15)
    return [x,y,speed_x,amplitude,frequency,0,
            fish_images[fish_type_index], fish_points[fish_type_index],
            move_right, False, 0, fish_type_index]

def spawn_dynamite():
    if dynamite_img is None: return None
    x=random.randint(50,SCREEN_WIDTH-50)
    y=random.randint(50,SCREEN_HEIGHT-50)
    speed_x=random.randint(1,3)*random.choice([-1,1])
    speed_y=random.randint(1,2)*random.choice([-1,1])
    return [x,y,speed_x,speed_y,0,0,dynamite_img]

# ===========================
# Menu Loop
# ===========================
def menu_loop():
    difficulty_selected = None
    bg_video = cv2.VideoCapture("background.mp4")
    title_font = pygame.font.SysFont(None, 150)

    for i, btn in enumerate(buttons):
        btn["rect"].center = (SCREEN_WIDTH//2, SCREEN_HEIGHT//2 + i*130)

    while difficulty_selected is None:
        ret, frame = bg_video.read()
        if not ret:
            bg_video.set(cv2.CAP_PROP_POS_FRAMES,0)
            ret, frame = bg_video.read()
        frame = cv2.resize(frame, (SCREEN_WIDTH, SCREEN_HEIGHT))
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame = np.rot90(frame)
        pygame_frame = pygame.surfarray.make_surface(frame)
        screen.blit(pygame_frame,(0,0))

        title_surface = title_font.render("FISH HUNTER 🐟", True, (255, 255, 0))
        title_rect = title_surface.get_rect(center=(SCREEN_WIDTH//2, SCREEN_HEIGHT//4))
        screen.blit(title_surface, title_rect)

        mouse_pos = pygame.mouse.get_pos()
        draw_buttons(buttons, mouse_pos)

        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                bg_video.release(); pygame.quit(); sys.exit()
            if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
                bg_video.release(); pygame.quit(); sys.exit()
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                for btn in buttons:
                    if btn["rect"].collidepoint(event.pos):
                        difficulty_selected = btn["text"]
                        fade_to_black(1.0)

        pygame.display.flip()
        clock.tick(30)
    bg_video.release()
    return difficulty_selected

# ===========================
# Main Game Loop
# ===========================
def run_game(difficulty_selected):
    # Difficulty settings
    if difficulty_selected=='Easy':
        spawn_interval = 1.0
        fish_speed_range = (1,2)
        dynamite_chance = 0.1
        fish_per_spawn = 2
    elif difficulty_selected=='Medium':
        spawn_interval = 0.8
        fish_speed_range = (2,4)
        dynamite_chance = 0.2
        fish_per_spawn = 3
    else:
        spawn_interval = 0.5
        fish_speed_range = (3,5)
        dynamite_chance = 0.3
        fish_per_spawn = 4

    mp_hands = mp.solutions.hands
    hand_detector = mp_hands.Hands(max_num_hands=1)
    cap = cv2.VideoCapture(0)

    score=0; lives=3; game_duration=60
    start_time=time.time()
    fish_list=[]; dynamite_list=[]
    last_spawn_time=time.time()
    game_over_flag=False

    # Bonus fish tracking
    bonus_fish_spawned=False
    bonus_fish_list=[]

    bg_video = cv2.VideoCapture("background.mp4")
    fade_in_from_black(1.0)

    while True:
        elapsed_time=time.time()-start_time
        time_left = game_duration - elapsed_time
        if elapsed_time>=game_duration or lives<=0:
            game_over_flag=True

        ret_bg, bg_frame = bg_video.read()
        if not ret_bg:
            bg_video.set(cv2.CAP_PROP_POS_FRAMES,0)
            ret_bg, bg_frame = bg_video.read()
        bg_frame = cv2.resize(bg_frame,(SCREEN_WIDTH,SCREEN_HEIGHT))

        ret, frame = cap.read()
        if not ret:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = hand_detector.process(rgb)

        finger_x=finger_y=hand_width=hand_height=0
        net_to_draw=None
        if result.multi_hand_landmarks:
            for handLms in result.multi_hand_landmarks:
                x_list=[int(lm.x*SCREEN_WIDTH) for lm in handLms.landmark]
                y_list=[int(lm.y*SCREEN_HEIGHT) for lm in handLms.landmark]
                min_x,max_x=min(x_list),max(x_list)
                min_y,max_y=min(y_list),max(y_list)
                finger_x,finger_y=(min_x+max_x)//2,(min_y+max_y)//2
                hand_width,hand_height=max_x-min_x,max_y-min_y
                thumb_tip = handLms.landmark[mp_hands.HandLandmark.THUMB_TIP]
                index_tip = handLms.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]
                thumb_dist = math.hypot(thumb_tip.x-index_tip.x, thumb_tip.y-index_tip.y)
                is_hand_closed = thumb_dist<0.05
                if net_img is not None:
                    size_offset = 20 if is_hand_closed else 40
                    net_w=int((hand_width+size_offset)*net_scale_factor)
                    net_h=int((hand_height+size_offset)*net_scale_factor)
                    net_resized = cv2.resize(net_img,(net_w,net_h))
                    net_to_draw=(net_resized,finger_x-net_w//2,finger_y-net_h//2)

        # Spawn normal fish and dynamite
        if time.time()-last_spawn_time>spawn_interval:
            for _ in range(fish_per_spawn):
                fish_list.append(spawn_fish(fish_speed_range))
            if random.random()<dynamite_chance:
                dyn=spawn_dynamite()
                if dyn: dynamite_list.append(dyn)
            last_spawn_time=time.time()

        # Spawn bonus fish at 30s left, once
        if not bonus_fish_spawned and time_left <= 30 and bonus_fish_img is not None:
            x=random.randint(50, SCREEN_WIDTH-100)
            y=random.randint(50, SCREEN_HEIGHT-100)
            bonus_fish_list.append([x, y, 0, 0, 0, 0, bonus_fish_img, bonus_fish_points, True, False, 0])
            bonus_fish_spawned=True

        # ===========================
        # Fish Logic
        # ===========================
        for fish in fish_list[:]:
            draw_x, draw_y = fish[0], fish[1]
            if not fish[9]:
                fish[0] += fish[2]
                fish[5] += 0.1
                fish[1] += int(fish[3]*math.sin(fish[5]*fish[4]))
            else:
                struggle_duration = 2.5
                elapsed_catch_time = time.time() - fish[10]
                if elapsed_catch_time < struggle_duration and net_to_draw is not None:
                    net_img_draw, net_x, net_y = net_to_draw
                    net_h, net_w = net_img_draw.shape[:2]
                    draw_x = net_x + net_w//2 + random.randint(-net_w//3, net_w//3)
                    draw_y = net_y + net_h//2 + random.randint(-net_h//3, net_h//3)
                else:
                    score += fish[7]
                    fish_list.remove(fish)
                    continue
            if draw_x < -100 or draw_x > SCREEN_WIDTH+100 or draw_y < -100 or draw_y > SCREEN_HEIGHT+100:
                fish_list.remove(fish)
                continue
            fish_img = fish[6] if fish[8] else cv2.flip(fish[6], 1)
            overlay_transparent(bg_frame, fish_img, draw_x-35, draw_y-35)

        # Bonus fish logic
        for bf in bonus_fish_list[:]:
            draw_x, draw_y = bf[0], bf[1]
            if not bf[9]:
                overlay_transparent(bg_frame, bf[6], draw_x-35, draw_y-35)
            else:
                struggle_duration = 4.0
                elapsed_catch_time = time.time() - bf[10]
                if elapsed_catch_time < struggle_duration and net_to_draw is not None:
                    net_img_draw, net_x, net_y = net_to_draw
                    draw_x = net_x + net_img_draw.shape[1]//2 + random.randint(-50,50)
                    draw_y = net_y + net_img_draw.shape[0]//2 + random.randint(-50,50)
                    overlay_transparent(bg_frame, bf[6], draw_x-35, draw_y-35)
                    if splash_sound:
                        splash_sound.play()
                else:
                    score += bf[7]
                    lives += 1
                    bonus_fish_list.remove(bf)

        # ===========================
        # Dynamite Logic
        # ===========================
        for dynamite in dynamite_list[:]:
            if dynamite[5] == 0:
                dynamite[0] += dynamite[2]
                dynamite[1] += dynamite[3]
                if dynamite[0]<0 or dynamite[0]>SCREEN_WIDTH: dynamite[2]*=-1
                if dynamite[1]<0 or dynamite[1]>SCREEN_HEIGHT: dynamite[3]*=-1
            else:
                if time.time() - dynamite[5] > 2:
                    dynamite_list.remove(dynamite)
            overlay_transparent(bg_frame, dynamite[6], dynamite[0]-30, dynamite[1]-30)

        # ===========================
        # Catch Logic
        # ===========================
        if finger_x!=0:
            hand_radius=int(math.hypot(hand_width,hand_height)/2)
            for fish in fish_list:
                if distance(finger_x,finger_y,fish[0],fish[1])<hand_radius and not fish[9]:
                    fish[9]=True; fish[10]=time.time()
            for bf in bonus_fish_list:
                if distance(finger_x,finger_y,bf[0],bf[1])<hand_radius and not bf[9]:
                    bf[9]=True; bf[10]=time.time()
                    if splash_sound:
                        splash_sound.play()
            for dynamite in dynamite_list[:]:
                if distance(finger_x,finger_y,dynamite[0],dynamite[1])<hand_radius and dynamite[5]==0:
                    lives -= 1
                    dynamite[5] = time.time()
                    dynamite[6] = boom_img
                    dynamite[2] = dynamite[3] = 0

        # ===========================
        # Net Drawing
        # ===========================
        if finger_x!=0 and net_to_draw is not None:
            net_img_draw,nx,ny=net_to_draw
            overlay_transparent(bg_frame,net_img_draw,nx,ny)

        # ===========================
        # Display
        # ===========================
        frame_rgb = cv2.cvtColor(bg_frame, cv2.COLOR_BGR2RGB)
        frame_rgb = np.rot90(frame_rgb)
        pygame_frame = pygame.surfarray.make_surface(frame_rgb)
        screen.blit(pygame_frame,(0,0))

        score_text = button_font.render(f"Score: {score}", True, (0,255,255))
        lives_text = button_font.render(f"Lives: {lives}", True, (255,0,0))
        time_text = button_font.render(f"Time: {int(time_left)}", True, (255,255,0))
        screen.blit(score_text,(10,10))
        screen.blit(lives_text,(10,50))
        screen.blit(time_text,(10,90))

        pygame.display.flip()
        clock.tick(30)

        if game_over_flag:
            fade_to_black(1.0)
            game_over_screen(score, difficulty_selected)
            break

    cap.release()
    bg_video.release()

# ===========================
# Game Over Screen
# ===========================
def game_over_screen(score, difficulty):
    game_over_buttons = [
        {"text": "Restart", "rect": pygame.Rect(0,0,200,60)},
        {"text": "Menu", "rect": pygame.Rect(0,0,200,60)}
    ]
    game_over_buttons[0]["rect"].center = (SCREEN_WIDTH//2, SCREEN_HEIGHT//2 + 150)
    game_over_buttons[1]["rect"].center = (SCREEN_WIDTH//2, SCREEN_HEIGHT//2 + 230)

    while True:
        screen.fill((0,0,0))
        game_over_text = font.render("GAME OVER", True, (255,0,0))
        final_score_text = button_font.render(f"Final Score: {score}", True, (0,255,255))
        screen.blit(game_over_text,(SCREEN_WIDTH//2 - game_over_text.get_width()//2, SCREEN_HEIGHT//3))
        screen.blit(final_score_text,(SCREEN_WIDTH//2 - final_score_text.get_width()//2, SCREEN_HEIGHT//2))

        mouse_pos = pygame.mouse.get_pos()
        draw_buttons(game_over_buttons, mouse_pos)

        pygame.display.flip()
        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                pygame.quit(); sys.exit()
            if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
                pygame.quit(); sys.exit()
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                if game_over_buttons[0]["rect"].collidepoint(event.pos):
                    fade_to_black(1.0)
                    run_game(difficulty)
                if game_over_buttons[1]["rect"].collidepoint(event.pos):
                    fade_to_black(1.0)
                    difficulty = menu_loop()
                    run_game(difficulty)
        clock.tick(30)

# ===========================
# Start Game
# ===========================
difficulty = menu_loop()
run_game(difficulty)