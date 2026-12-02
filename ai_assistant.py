from ai_assistant import ask_ai
from openai import OpenAI


client = OpenAI(
    api_key="YOUR_API_KEY"
)


def ask_ai(question):

    response = client.chat.completions.create(

        model="gpt-4.1-mini",

        messages=[

            {
                "role":"system",
                "content":
                "You are an AI Manufacturing Assistant. Answer questions about manufacturing, machines, maintenance and industry."
            },

            {
                "role":"user",
                "content":question
            }

        ]

    )


    return response.choices[0].message.content