import json
from tools import ContextCallPipeline

def run_simulations():
    print("==================================================")
    print("   CONTEXTCALL AI - LIVE TRIAGE SIMULATION        ")
    print("==================================================")

    pipeline = ContextCallPipeline()

    # 10 Simulated Call Transcripts
    test_calls= [('BlockSpam',"Hello, we have been trying to reach you about your car's extended warranty. Please press 1 to speak to a representative."),
    ('EscalateToHuman', "Hi António, this is mom. Are you free? I need to talk to you about the hospital right now, it's an emergency."),
    ('HandleAutonomously',"Hey, I'm calling from Acme Corp. I wanted to follow up on the Q3 invoice for our freelance account. Has it been paid?"),
    ('BlockSpam',"Congratulations! You've won a $1000 Amazon gift card. Just give me your credit card details to cover the $5 shipping fee."),
    ('EscalateToHuman', "Hi, this is John from MegaTech. We are ready to sign the big contract and need to speak with you immediately before the deadline."),
    ('HandleAutonomously',"Hello, I was just calling to find out what your business hours are for this week?"),
    ('EscalateToHuman',"Hi, this is Dr. Smith's office calling to remind you of your dentist appointment tomorrow at 10 AM."),
    ('EscalateToHuman',"Hey dude, it's Francisco. Just calling to see if you want to grab a beer later tonight after work. Let me know."),
    ('BlockSpam',"This is the IRS. You have an outstanding warrant for tax fraud. Press 1 immediately to speak to an agent or you will be arrested."),
    ('BlockSpam',"Hi there, my name is Sarah and I'm calling from Solar Solutions. Do you have a few minutes to talk about installing solar panels on your roof?")
    
    ]   
   
    correct = 0

    for i, (expected, transcript) in enumerate(test_calls, 1):
        print(i)
        print(transcript)
        result = pipeline.process_live_call(transcript)
        print(result)
        tool_name = result["tool_called"]
        if tool_name == expected:
            correct = correct + 1
    print(f'Score(number of correct answers) = {correct}/{len(test_calls)}')

    print("\n==================================================")
    print("   CONTEXTCALL AI - POST-CALL SAVING SIMULATION   ")
    print("==================================================")
    
    # A full conversation transcript for Workflow 2
    full_call = (
        "Caller: Hi, this is Alex from Horizon Designs.\n"
        "AI: Hello Alex, how can I help you today?\n"
        "Caller: I just wanted to leave a message for Zakael. We reviewed the new dashboard mockups and they look great. "
        "However, we need him to update the color scheme to match our new brand guidelines by next Tuesday, October 20th. "
        "Also, tell him to send the final invoice for $4,500 to our billing department at billing@horizon.com.\n"
        "AI: I will make sure Zakael gets this message. Is there anything else?\n"
        "Caller: No, that's all. Thank you!"
    )

    print("\n--- Post-Call Processing ---")
    print(f"Full Transcript:\n{full_call}\n")
    
    save_result = pipeline.process_post_call(full_call)
    
    if "error" in save_result:
        print(f"Result     : [ERROR] {save_result['error']}")
    else:
        tool_name = save_result["tool_called"]
        args = save_result["arguments"]
        print(f"Action     : 💾 {tool_name}()")
        print(f"Arguments  : {json.dumps(args, indent=2, ensure_ascii=False)}")


if __name__ == "__main__":
    run_simulations()
