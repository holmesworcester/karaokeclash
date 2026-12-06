form Sing a scored melody using the independent mic
    sentence audio
    sentence tier
    sentence output
endform
Read from file: audio$
manipulation = To Manipulation: 0.01, 65, 550
pitch = Read from file: tier$
selectObject: manipulation, pitch
Replace pitch tier
selectObject: manipulation
Get resynthesis (overlap-add)
Save as WAV file: output$
