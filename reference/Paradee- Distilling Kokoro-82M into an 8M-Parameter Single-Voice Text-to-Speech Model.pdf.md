# Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model

Sahil Mahendrakar

September 2026

## Abstract

We distill Kokoro-82M, a widely used open text-to-speech model with 54 voices, into Paradee, an 8.07M-parameter model that speaks one of them. Paradee keeps Kokoro’s architecture with much narrower layers, and each of its two halves is trained separately against the frozen teacher. It has 10× fewer parameters and needs 15× less compute. We first synthesize a corpus with the teacher and keep its durations, pitch, energy and phoneme features. We then train a small text side to predict these values, and a small decoder to turn the teacher’s saved values into the teacher’s audio, first with spectral losses and then adversarially. Finally, we connect the two halves and quantize the weights to int8. It needs no alignment learning and no joint training, and it runs on one laptop. Stored in int8, Paradee is 8.5 MB, runs 25× faster than real time on one CPU thread, and scores 4.41 on UTMOS against the teacher’s 4.52. The student initially kept a slight buzz, which we trace to the phase of voiced speech between 2 and 8 kHz. A phase-locking filter applied after synthesis removes most of it, with no training and no extra parameters. Code, model files and audio samples are at github.com/sahilmahendrakar/paradee.

## 1 Introduction

Text-to-speech that runs on the device, without a server, has to be small enough to ship, fast enough to run faster than real time on a CPU, and natural enough to listen to for long stretches. Kokoro-82M [11] is a widely used open-weight text-to-speech model with high naturalness for its size. It is derived from StyleTTS 2 [31] and ships 54 voices, but it has 82 million parameters and needs 55 GFLOP per second of audio.

Many applications only ever use one voice. We ask how small Kokoro can get if it has to speak just one voice, and whether that can be done cheaply. Its authors trained it with about 1,000 A100 GPU-hours [11], whereas we want a student that can be distilled and run on one laptop.

Our approach follows the structure of the teacher (Figure 1). Kokoro has two halves. The text side predicts durations, pitch, energy and phoneme features, and the decoder turns them into audio. We first run the teacher on 12,000 English sentences. For each one we save the audio it produced along with the values it computed on the way, namely the duration of each phoneme, the pitch and energy contours, and the phoneme features passed to the decoder. These saved outputs are the training data for both halves of the student.

We then shrink each half and train it separately against the teacher, which stays frozen, meaning its weights are never updated and it only supplies targets. The student text side reads the phonemes and learns to predict the teacher’s saved durations, pitch, energy and phoneme features. The student decoder is given the teacher’s saved durations, pitch, energy and phoneme features as input and learns to reproduce the teacher’s saved audio from them. Because each half trains against fixed teacher outputs, no alignment has to be learned.

To join them, we connect the student text side’s outputs to the student decoder’s inputs. At inference the text side reads the phonemes and predicts a duration for each one. These durations stretch its phoneme features to one per audio frame, and it then predicts pitch and energy for every frame. The decoder turns these into audio, and nothing is retrained after the halves are joined. Last, we quantize the weights to 8-bit integers, which makes the model four times smaller with no measurable change in UTMOS.

The result, Paradee, has 8.07M parameters (10× fewer than the teacher’s 81.8M) and needs 15× less compute. Stored in int8, it is 8.5 MB, runs 25× faster than real time on one CPU thread, and scores 4.41 on UTMOS [44] against the teacher’s 4.52.

Our contributions are:

1. A simple single-voice distillation method (Section 4). Each half is distilled separately against the frozen teacher and the halves are joined without joint training. It needs no alignment learning and no teacher at inference time, and it trains on one laptop.

2. What we learn from distilling the halves separately (Section 6). Pairing each student half with the other half of the teacher shows what each one costs. A 4.2M text side scores UTMOS 4.36 through the teacher’s decoder, and a 7.1M one does no better. The 3.9M decoder scores 4.37 from the teacher’s text side. Together the two halves score 4.39, so their errors do not add up. For the decoder, the balance of the training losses matters more than its size. Lowering the weight of the spectral loss so that the adversarial critics could take efect raised UTMOS from 3.0 to 4.4, while making the decoder wider or twice as large did not help. Finally, the text side must be trained to match the teacher’s durations, pitch, energy and phoneme features directly. A text side trained instead to make the teacher’s decoder sound good reached the teacher’s own score with that decoder, but fell to 3.78 with the student decoder, against 4.39 for the directly trained one.

3. A map of where Kokoro spends its parameters and compute (Section 3). The waveform generator is a quarter of the parameters but 89% of the compute, and the small text side is the part most sensitive to quantization.

4. A diagnosis and fix for the student’s residual buzz (Section 7). Listening tests place it in the phase of voiced speech between 2 and 8 kHz, just above where Kokoro’s harmonic excitation stops, and a training-free phase-locking filter removes most of it.

## 2 Background

Kokoro follows the StyleTTS 2 design [28, 31]. Text is converted to phonemes, and the model then works in two halves (Figure 1, top), both of which receive a style vector that selects the voice.

The text side decides what to say and how. A phoneme-level BERT [30] with the ALBERT architecture [25] reads the phonemes, and a prosody predictor turns them into a duration for each phoneme, a pitch contour (F0) and an energy contour. A separate text encoder produces 512-channel features that describe the sound of each phoneme (we call them the phoneme features). After they are stretched by the durations, they are passed to the decoder.

The acoustic side, or decoder, decides what the waveform looks like. It works in two stages. First, a stack of residual convolutional blocks with adaptive instance normalization (AdaIN) [14] combines the phoneme features with the pitch and energy contours, conditioned on the style vector. These blocks account for 41% of Kokoro’s parameters. Then a waveform generator, an iSTFTNet [16] built on HiFi-GAN [22], turns the result into audio at 24 kHz. To help it produce voiced sounds, the generator is also given a tone computed from the predicted pitch, made of sine waves at the pitch and its first eight overtones [49].

Kokoro-82M (teacher), voice af\_heart  
![](images/5618a51056bda741cfa1372d3162660d6d9ffed47a76a565cebf1cc677fcb0b2.jpg)  
Paradee (student), used alone at inference

Figure 1: Kokoro’s two halves (top) and Paradee’s (bottom). Each student half learns from the frozen teacher separately (dashed arrows). At inference the two student halves are connected and turn phonemes into audio on their own, without the teacher.

<table><tr><td>Subsystem</td><td>Parameters</td><td>Share</td></tr><tr><td>Decoder AdaIN encode/decode blocks (1024 channels)</td><td>33.6M</td><td>41%</td></tr><tr><td>Decoder iSTFTNet generator</td><td>19.7M</td><td>24%</td></tr><tr><td>LSTMs (text encoder and prosody predictor)</td><td>11.2M</td><td>14%</td></tr><tr><td>ALBERT (12 shared layers, 768 hidden) and its output projection</td><td>6.7M</td><td>8%</td></tr><tr><td>F0, energy and duration heads</td><td>6.6M</td><td>8%</td></tr><tr><td>Text encoder CNN and phoneme embedding</td><td>4.0M</td><td>5%</td></tr><tr><td>Total (PyTorch)</td><td>81.8M</td><td></td></tr></table>

Table 1: Parameter census of Kokoro-82M v1.0.

## 3 Analysis of the teacher

Before training anything, we measured how Kokoro’s parameters and compute are divided among its parts and how sensitive each part is to quantization. These decide which part must shrink most. All measurements use Kokoro-82M v1.0 with voice af\_heart on an Apple M4 Pro.

Parameter and compute breakdown. Figure 2 and Table 1 split the model into three parts. The text side holds 35% of the parameters, the decoder’s AdaIN blocks 41% and the generator 24%. The compute is split very diferently. The generator performs 89% of the 55 GFLOP needed per second of audio, because its last stages run convolutions at 60× the frame rate. The text side is under 10%. So on a CPU, run time is dominated by the generator’s per-sample convolutions, not by the parameter count. Any large speed-up therefore has to come from shrinking the generator, whatever happens to the text side.

Quantization sensitivity. Storing Kokoro’s weights in 8 bits barely changes its output, and every quantized version of the teacher we tried still scored 4.52–4.54 on UTMOS. The small text side is the most sensitive part, because a slightly changed duration shifts every sound that follows.

![](images/8287785c25abff26e70db9ec948f8a0055d0d5b76a024d404e0a57d474b4d568.jpg)  
Figure 2: Share of Kokoro’s parameters and of its compute (FLOPs per second of audio) in each part. The text side is ALBERT, the text encoder and the prosody predictor. The waveform generator is a quarter of the parameters but almost all of the arithmetic.

The common int8 download of Kokoro sounds worse mainly because it also quantizes activations. Appendix B gives the full breakdown.

## 4 Method

## 4.1 Single-voice specialization

Paradee is trained for a single voice, af\_heart. Because the voice is fixed, we remove the style input from both halves of the student and replace it with a learned constant vector. In Kokoro, the style vector for a given voice also changes with the length of the utterance, so the student has to learn this dependence on length from the training data.

## 4.2 Teacher corpus

We synthesized 12,000 English sentences from WikiText-103 [35] with the teacher, 23.9 hours of audio. For every sentence we stored the phonemes, the predicted durations, F0 and energy contours, the phoneme features and the waveform (6.9 GB). Waveforms were generated on CPU with a fixed seed per sentence so the excitation can be reproduced exactly, since Kokoro’s output difers slightly between CPU and GPU. The first 200 sentences are held out for evaluation.

## 4.3 Student architecture

Each student half is Kokoro’s own code with smaller widths, so every student layer has a teacher counterpart to learn from.

Text side (4.23M parameters). It has an ALBERT with 256 hidden units, 6 layers and 4 heads, and a prosody predictor and text encoder with 192 channels and 3 layers. A 2-layer MLP projects the 192-channel text features up to the 512 channels the decoder expects. We also trained a variant with a linear projection (4.0M) and a wider one (7.1M).

Decoder (3.85M parameters). The decoder keeps Kokoro’s layout, with 256 channels in the AdaIN blocks instead of 1,024 and 128 in the generator instead of 512. It also keeps Kokoro’s upsampling factors, kernel sizes (3, 7, 11), excitation module and iSTFT head. The whole decoder needs 3.36 GFLOP per second of audio, 15× less than the teacher’s decoder, and its generator has 1.19M parameters. Table 8 in the appendix lists the other sizes we built.

## 4.4 Training

Text side. The student reads phonemes and is trained, with the teacher’s durations given (teacher forcing), to predict the teacher’s log durations, pitch, energy and phoneme features with L1 losses. We train it for 8,000 steps at batch size 32 with AdamW and a learning rate of $5 \times 1 0 ^ { - 4 }$

Decoder. The student decoder is fed the teacher’s own phoneme features, pitch and energy and trained to reproduce the teacher’s waveform on 1.6 s segments. Stage one uses only spectral losses, which compare how loud each frequency is over time in the student’s audio and the teacher’s, ignoring phase. The first is a log-mel L1 loss, which compares spectrograms on the mel scale, a frequency scale spaced the way human hearing works. The second is a multi-resolution STFT loss [50], which compares ordinary spectrograms at three resolutions (FFT sizes 512, 1024 and 2048). Stage one runs for 50,000 steps at batch size 16 and a learning rate of $2 \times 1 0 ^ { - 4 }$ . Stage two adds HiFi-GAN-style adversarial training [22], in which small discriminator networks learn to tell the student’s audio from the teacher’s and the student learns to fool them. We use a multi-period discriminator (periods 2, 3, 5, 7 and 11) and a multi-resolution spectrogram discriminator [15], 3.2M parameters together, with least-squares GAN losses and feature matching, at batch size 8. We ran 5,000 steps with the spectral losses weighted 10 times the adversarial loss, then 5,000 more with them weighted 3 times.

Assembly. The two halves are then connected with no joint training, as described in Section 1.

## 4.5 Phase-locking filter

After synthesis, a filter with no parameters corrects the phase of voiced speech between 2 and 8 kHz. Section 7 describes and evaluates it.

## 4.6 Post-training quantization

Every weight matrix is quantized to int8 per output channel with an fp16 scale, and all other parameters are kept in fp16. Saved this way, the whole model is an 8.45 MB file, against 32.5 MB in fp32.

## 5 Experimental setup

Metrics. DTW log-mel L1 compares the spectrogram of a rendition with the teacher’s after aligning the two in time with dynamic time warping (DTW), which locally stretches or compresses one of them so that matching sounds line up. A rendition that is slightly faster or slower is therefore not penalized for timing alone. It is good for teacher-forced comparisons where timing is fixed, but it saturates for free-running students, whose valid prosody difers from the teacher’s (a 3% speed change alone scores 0.36). UTMOS [44] is a neural network trained on human ratings to predict the mean opinion score (MOS) that listeners would give a clip for naturalness, on a scale from 1 (bad)

<table><tr><td></td><td>Kokoro-82M (teacher)</td><td>Paradee (student)</td></tr><tr><td>Parameters</td><td>81.8M</td><td>8.07M (10.1× fewer)</td></tr><tr><td>Weights on disk</td><td>325 MB fp32 ONNX; 82 MB int8</td><td>8.45 MB int8</td></tr><tr><td>Compute per second of audio</td><td>55 GFLOP</td><td>3.4 GFLOP (15× less)</td></tr><tr><td>Speed, PyTorch, 1 CPU thread</td><td>7.6× real time</td><td>25.0× real time</td></tr><tr><td>Decoder alone, onnxruntime, 1 CPU thread</td><td></td><td>20.5× real time</td></tr><tr><td>UTMOS, fp32</td><td>4.52 ± 0.003</td><td>4.41 ± 0.01</td></tr><tr><td>UTMOS, int8</td><td></td><td>4.41 ± 0.01</td></tr><tr><td>Whisper WER</td><td>5.7%</td><td>5.7%</td></tr><tr><td>Speaker similarity to the teacher</td><td></td><td>0.958 ± 0.002</td></tr></table>

Table 2: Paradee against its teacher. The student uses the 4.23M text side (feature-supervised, MLP projection), the 3.85M decoder after both training stages, and the phase-locking filter. UTMOS, WER and speaker similarity are over 200 held-out sentences, with 95% confidence intervals.

to 5 (excellent). We use its utmos22\_strong checkpoint, and it is our main metric for comparing free-running students. All UTMOS scores are averages over the 200 held-out sentences. The 95% confidence interval of the mean is ±0.003 for the teacher and between ±0.01 and ±0.04 for the students. Word error rate (WER) comes from transcribing the audio with Whisper (base) and comparing it with the source text. It measures intelligibility, and it barely separates our models, so we report it only for the main result. Speaker similarity is the cosine between Resemblyzer speaker embeddings [43] of a system’s utterance and the teacher’s utterance of the same sentence. We also compared samples by listening throughout, which the author did informally.

Hardware. All training ran on one MacBook Pro (Apple M4 Pro, 24 GB) using the MPS backend. Speed is measured on the same machine on one CPU thread, over 8 held-out sentences (about 61 seconds of audio), excluding grapheme-to-phoneme conversion for both models.

## 6 Results

## 6.1 Main result

Table 2 compares Paradee with its teacher. With a tenth of the parameters and a fifteenth of the compute, Paradee scores 4.41 on UTMOS against the teacher’s 4.52, has the same word error rate, and runs 3.3 times faster on one CPU thread. Speed improves less than compute (3.3× against 15×) because at this size PyTorch’s per-operation overhead on small convolutions and LSTMs dominates. The phase-locking filter takes 5% of the run time. Int8 weights cost nothing measurable (UTMOS 4.41 in both cases), and intelligibility is the same as the teacher’s (WER 5.7% for both). Quantizing to 4 bits, however, lowered the decoder’s UTMOS to 3.98 in an earlier test on 3 sentences, although the teacher’s much larger decoder blocks changed little at 4 bits (Appendix B). A small model has no redundant channels left to absorb the rounding.

Paradee keeps the teacher’s voice. Its speaker similarity to the teacher on the same sentences is 0.958. For reference, a diferent Kokoro voice, af\_bella, reading the same sentences scores 0.842.

Table 3 compares Paradee with three small open models. It also lists the released version of Paradee, a single int8 ONNX file with the phase-locking filter built in, measured on the same sentences. It is slightly larger and slower than our PyTorch model because of how the model and filter are packaged, and its quality is the same. Paradee scores highest on UTMOS among them and has the smallest file. Kokoro-7M-Distill [36], the closest in design, runs about 1.4 times as fast but scores 0.23 lower on UTMOS, and KittenTTS [21] has the lowest word error rate.

<table><tr><td>Model (voice)</td><td>Params</td><td>File size</td><td>Speed</td><td>UTMOS</td><td>WER</td></tr><tr><td>Kokoro-82M, teacher (af_heart)</td><td>81.8M</td><td>325 MB</td><td>7.6×</td><td>4.52 ± 0.003</td><td>5.7%</td></tr><tr><td>Paradee (af_heart)</td><td>8.07M</td><td>8.45 MB</td><td>25.0×</td><td>4.41 ± 0.01</td><td>5.7%</td></tr><tr><td>Paradee, released ONNX file</td><td>8.07M</td><td>9.0 MB</td><td>17.8×</td><td>4.41</td><td>6.0%</td></tr><tr><td>Kokoro-7M-Distill (af_msa)</td><td>7.48M</td><td>30.1 MB</td><td>35.5×</td><td>4.18 ± 0.03</td><td>7.4%</td></tr><tr><td>Piper, en_US-lessac-medium</td><td>15.7M</td><td>63.2 MB</td><td>15.4×</td><td>4.36 ± 0.02</td><td>8.8%</td></tr><tr><td>KittenTTS nano 0.8 (Bella)</td><td>14.0M</td><td>56.8 MB</td><td>10.7×</td><td>4.01 ± 0.04</td><td>5.5%</td></tr></table>

Table 3: Paradee against other small open models on the same 200 held-out sentences, with the same scoring. File size is the model as distributed (Paradee int8, the others fp32). Speed is real-time factor on one CPU thread of the same machine. Paradee and the Kokoro models are timed from phonemes. Piper and KittenTTS are timed from text, so their times include phonemization. Each model speaks its own voice, so UTMOS compares naturalness, not closeness to af\_heart.

<table><tr><td>Text side, rendered by the teacher decoder</td><td>Params</td><td>DTW log-mel</td><td>UTMOS</td></tr><tr><td>Teacher text side</td><td>28M</td><td>0.12 (floor)</td><td>4.52</td></tr><tr><td>Student s, linear projection</td><td>4.0M</td><td>0.97</td><td>4.15</td></tr><tr><td>Student s, MLP projection</td><td>4.2M</td><td>0.91</td><td>4.36</td></tr><tr><td>Student m, MLP projection</td><td>7.1M</td><td>0.89</td><td>4.35</td></tr><tr><td>Student s, MLP, trained through the teacher decoder</td><td>4.2M</td><td>0.99</td><td>4.52</td></tr></table>

Table 4: Text-side students, each rendered by the frozen teacher decoder on the 200 held-out sentences. The teacher row’s DTW is the teacher against a second run of itself with a diferent random seed. The last row adds a log-mel loss on audio produced by passing the student’s outputs through the frozen teacher decoder. It has the worst DTW but the best UTMOS, because it learns prosody that sounds natural but difers from the teacher’s rendition.

## 6.2 Text-side students

We first tested each student text side by plugging it into the frozen teacher decoder (Table 4).

Efect of size. Growing the text side from 4.2M to 7.1M improved every teacher-forced loss slightly but left the free-running result unchanged (DTW 0.91 against 0.89, UTMOS 4.36 against 4.35). The remaining gap is set by the training objective, not capacity.

Feature projection. The teacher’s 512 phoneme-feature channels are highly redundant. About 190 dimensions hold 90% of their variance and 430 hold 99%. A student with 192 channels and a linear projection can express at most 192 of those dimensions, and it came close to the best error any such projection allows (0.079 against 0.068), so the projection, not the student, was the limit. Replacing the linear projection with a small two-layer network (an MLP) removed this limit. Its error fell to 0.066, below what any linear projection can reach, and UTMOS rose from 4.15 to 4.36. To see where the remaining error comes from, we took one kind of output at a time from the student and the rest from the teacher, and measured the distance to the teacher’s audio on 8 held-out sentences. Compared with the teacher’s own floor of 0.12, student phoneme features add about 0.47, student pitch and energy about 0.35, and student durations only about 0.13.

<table><tr><td>Decoder A (3.85M) training</td><td>Decoder alone</td><td>Full student</td></tr><tr><td>Spectral losses only, 50k steps</td><td>2.98</td><td>3.00</td></tr><tr><td>+ adversarial, spectral weight 45, 3k steps</td><td>3.02</td><td></td></tr><tr><td>+ adversarial, spectral weight 10, 5k steps</td><td>4.29</td><td>4.32</td></tr><tr><td>+ adversarial, spectral weight 3, 5k more steps (stage two)</td><td>4.37</td><td>4.39</td></tr><tr><td>+ phase-locking filter (Paradee)</td><td></td><td>4.41</td></tr></table>

Table 5: UTMOS of the student decoder (driven by the teacher’s text side) and of the full student, over 200 held-out sentences. The teacher scores 4.52.

Training through the teacher decoder. We also tried giving the text side one more training objective. Its predictions are passed through the frozen teacher decoder, and the resulting audio is compared with the teacher’s recording using a log-mel loss. This lifted the 4.2M text side to the teacher’s own score (4.52). But those features were specialized to the teacher’s decoder. Connected to Paradee’s student decoder, they scored 3.78, while the text side trained on the teacher’s values directly scored 4.39 with the same decoder. Features learned by matching the teacher’s features transfer to a new decoder, and features learned by pleasing one particular decoder do not. Paradee therefore uses the feature-supervised text side.

## 6.3 Decoder students

With spectral losses alone the small decoder converged to a DTW distance of 0.50 but scored only 2.98 on UTMOS (Table 5). At this point the full student sounds like the af\_heart voice with a second, robotic voice speaking at the same time. Spectrograms show why. The student keeps crisp harmonic stripes up to 6–8 kHz, whereas the teacher’s harmonics dissolve into breathy noise above 3–4 kHz, so the sine excitation leaks through almost unchanged. Level, frequency balance and silence were all correct.

Adversarial training fixes most of this, but only once the critics are allowed to matter. With HiFi-GAN’s default spectral weight of 45, the spectral term outweighed the adversarial terms about 15 to 1, and UTMOS barely moved in 3,000 steps (2.98 to 3.02). Lowering the weight to 10 and then 3 raised the decoder to 4.37 and the full student to 4.39. The phase-locking filter adds little to UTMOS (4.39 to 4.41) but is what removes most of the audible buzz (Section 7).

Joining the halves. With spectral-only decoders, the student text side through the teacher decoder scored 0.87 on DTW, the teacher text side through the student decoder 0.50, and the full student 0.81, better than the text side alone. The teacher decoder, trained on exact features, amplifies small feature errors. The student decoder, trained on audio, is more forgiving. Measuring each half against the other teacher half therefore overstates what the combination loses, and we did not need joint training. The final models show the same on UTMOS. The student text side through the teacher decoder scores 4.36 and the teacher text side through the student decoder 4.37, each about 0.15 below the teacher, yet the full student scores 4.39 before the filter.

## 7 Residual buzz and the phase-locking filter

After adversarial training, the student’s one audible flaw was a slight buzz on voiced sounds. To locate it, we combined the magnitude of the student’s spectrogram with the teacher’s phase, and the reverse, using identical excitation. The student’s magnitude with the teacher’s phase had no audible buzz (UTMOS 4.49, against 4.37 for the student and 4.52 for the teacher), while the teacher’s magnitude with the student’s phase still buzzed (4.45). Swapping in the teacher’s phase only between 2 and 8 kHz was enough to remove it. This band starts just above the reach of the excitation tone, whose 9 harmonics end near 1.9 kHz for this voice. Above that frequency the generator has to synthesize the harmonics itself, and the small student gets their timing slightly wrong.

Changes to training did not remove the buzz. Wider critics, direct waveform and phase losses, distilling the teacher’s final layer, and larger decoders all left it audible.

We therefore correct the phase after synthesis instead, through a phase-locking filter. The decoder already produces its own excitation tone, whose harmonics have steady phase. In voiced frames and in the 2–8 kHz band, the filter measures how far the output’s phase drifts from this tone, smooths that drift over about a third of a second, and resynthesizes the audio with the smoothed phase and the original magnitude. The idea is close to identity phase locking in the phase vocoder [26]. The filter has no parameters and takes about 5% of Paradee’s run time. By ear, it removes most of the buzz. A slight buzz remains on some stressed syllables, where the student is 3–6 dB quieter than the teacher between 2 and 8 kHz, which no phase correction can fix. UTMOS barely registers the change (4.39 to 4.41), and it did not track this artifact reliably elsewhere either, rating a larger decoder 0.5 lower than one that sounded the same by ear. For this artifact we therefore relied on listening.

## 8 Related work

Kokoro and its lineage. Kokoro-82M [11] uses the StyleTTS 2 architecture [31] without its difusion and encoder parts. StyleTTS 2 builds on StyleTTS [28], which introduced the styleconditioned duration, pitch and energy predictor that Paradee’s text side imitates, and on PL-BERT [30], a phoneme-level ALBERT [25]. The decoder is an iSTFTNet [16], a HiFi-GAN [22] whose last layers are replaced by a small inverse STFT, with Snake activations from BigVGAN [27] and a harmonic sine excitation from the neural source-filter family [48, 49]. HiFTNet [29] combines the same two ideas as a standalone vocoder. The hn-NSF model [48] learns a maximum voiced frequency above which the excitation is noise, which is directly relevant to our finding that the student’s defect begins where Kokoro’s fixed 9-harmonic excitation ends.

Distilling and compressing speech synthesis. Knowledge distillation [12] entered TTS through FastSpeech [41], which takes durations from an autoregressive teacher and trains on its outputs, and FastSpeech 2 [42], which adds explicit pitch and energy predictors. Paradee’s text side is supervised the same way, but also on the teacher’s phoneme features. LightSpeech [33] profiled FastSpeech’s components before compressing it 15×, a precedent for our census. Lai et al. [24] studied how pruning TTS models and vocoders afects naturalness, intelligibility and prosody. Vocoder distillation dates to Parallel WaveNet [47]. More recently, Du et al. [9] distilled a teacher’s intermediate features into an amplitude-and-phase iSTFT vocoder, whereas distilling the teacher’s iSTFT head did not help us (Section 7). StyleTTS-ZS [32] “distills” within the StyleTTS family, but it distills the difusion sampler, not the model size.

The closest published work is Nix-TTS [6], which distills VITS [20] module by module into a 5.23M student that runs 3× faster on CPU. sanoTTS [46] distills VITS voices from Piper into students under 2M parameters for microcontrollers, and notes that aggregate quality predictors missed a sibilant failure. Both distill a VITS teacher, whose decoder is a HiFi-GAN without a harmonic source, and neither studies the excitation or phase efects we report.

Distilling Kokoro. We know of no paper that distills Kokoro or StyleTTS 2 into a small model. Pipatanakul et al. [40] train a full-size Kokoro as a single-voice Thai student on synthetic speech, so there Kokoro is the student and is not compressed. The closest work is an unpublished model, Kokoro-7M-Distill [36], released on Hugging Face in September 2026 while this work was under way. It is a 7.48M single-voice English student of Kokoro-82M with the same broad shape as Paradee. It uses teacher durations, a narrowed decoder, multi-resolution STFT and log-mel losses, multi-period and multi-resolution critics, and a WavLM feature-matching term [5]. Its training notes report UTMOS 4.14 and observe that without the WavLM term the output “stays subtly robotic”, which may be the artifact we analyze. The two eforts are independent. Paradee difers in supervising the teacher’s internal pitch, energy and phoneme features and in training the two halves separately. It also adds an analysis of the teacher’s parameters, compute and quantization sensitivity and the localization of the residual artifact. On our 200 held-out sentences, with its matching voice pack, it scores UTMOS 4.18 against Paradee’s 4.41 and runs about 1.4 times as fast (Table 3).

Small on-device TTS. Piper [10] ships per-voice VITS models and is the usual local baseline. KittenTTS [21] credits the StyleTTS 2 architecture. Its smallest model has 14M parameters and eight voices, and it is not described as distilled. SupertonicTTS [19] is an eficient 44M flow-matching system trained from scratch. MB-iSTFT-VITS [18] makes an end-to-end model light by using a multi-band iSTFT decoder. For Kokoro itself, community int8 ONNX exports [38] are about 86–92 MB, against Paradee’s 8.45 MB.

Small iSTFT vocoders and phase. Vocos [45] predicts a full-resolution spectrum and phase at frame rate and inverts it with one iSTFT, and iSTFTNet2 [17] and WaveNeXt [37] push the same direction. APNet and APNet2 [2, 8] and FreeV [34] predict amplitude and phase explicitly, and use anti-wrapping phase losses [1] that handle the ±π wrap-around of phase. Wavehax [51] argues that time-frequency vocoders lack a harmonic prior and adds one, which matches our diagnosis that the small decoder fails exactly where the harmonic prior stops. The perceptual importance of phase in speech is well established [39], and loss of phase coherence across bins is the classical “phasiness” of the phase vocoder, which identity phase locking addresses [26]. On the critic side, our multi-period and multi-resolution discriminators come from HiFi-GAN and UnivNet [15, 22] and see only waveforms and magnitudes. EnCodec’s [7] and DAC’s [23] discriminators look at complex spectra and split them into bands, and StyleTTS 2 adds a WavLM-based discriminator. The multi-resolution STFT loss is from Parallel WaveGAN [50].

Evaluating naturalness automatically. UTMOS [44] and its successor [4] predict MOS well on average, but recent work shows score-preserving degradations that UTMOS does not penalize [13] and that reference-free metrics do not reliably pick the clip listeners prefer among modern TTS systems [3]. Our results are a concrete case. UTMOS rated one decoder 0.5 lower than another that sounded the same by ear, and it scores audibly buzzy output only 0.13 below the teacher.

## 9 Limitations

Paradee speaks only a single English voice, and we did not train it to speak any other voices or languages. It can only be as good as its teacher and inherits the teacher’s mispronunciations. The quality evidence rests on an automatic predictor over 200 sentences and on informal listening by the author, rather than a formal listening test. Besides the teacher, we compare against only three small open systems, each speaking a diferent voice. Speed was measured on one machine only. Paradee keeps a slight buzz on some voiced sounds, caused by phase and loudness errors in the 2–8 kHz band.

## 10 Conclusion

An application that needs one voice does not need most of Kokoro. Kokoro’s architecture with much narrower layers, its two halves trained separately against the frozen teacher on one laptop, keeps most of its naturalness at a tenth of the parameters and a fifteenth of the compute. The text side compresses easily. The dificulty is concentrated in the waveform generator, and specifically in the phase of voiced speech just above the band that the excitation signal covers. A filter that locks that phase to the model’s own excitation, with no training, removes most of the resulting buzz. We hope the teacher census, the quantization map and the buzz diagnosis save others the same search. Code is available at github.com/sahilmahendrakar/paradee, and the model files and audio samples at huggingface.co/sahilmahendrakar/Paradee-8M-v1.0.

## References

[1] Yang Ai and Zhen-Hua Ling. Neural speech phase prediction based on parallel estimation architecture and anti-wrapping losses. In Proc. IEEE ICASSP, 2023. arXiv:2211.15974.

[2] Yang Ai and Zhen-Hua Ling. APNet: An all-frame-level neural vocoder incorporating direct prediction of amplitude and phase spectra. IEEE/ACM Transactions on Audio, Speech, and Language Processing, 2023. arXiv:2305.07952.

[3] Antonis Asonitis, Juan Pablo Zuluaga Gomez, Francesco Verdini, Aref Farhadipour, Marzieh Razavi, Pierre-Edouard Honnet, and Vijeta Avijeet. The limits of reference-free speech quality metrics as evaluators and rewards on modern text-to-speech. arXiv preprint arXiv:2609.13150, 2026.

[4] Kaito Baba, Wataru Nakata, Yuki Saito, and Hiroshi Saruwatari. The T05 system for the VoiceMOS challenge 2024: Transfer learning from deep image classifier to naturalness MOS prediction of high-quality synthetic speech. In Proc. IEEE Spoken Language Technology Workshop (SLT), 2024. arXiv:2409.09305.

[5] Sanyuan Chen, Chengyi Wang, Zhengyang Chen, Yu Wu, Shujie Liu, Zhuo Chen, Jinyu Li, Naoyuki Kanda, Takuya Yoshioka, Xiong Xiao, et al. WavLM: Large-scale self-supervised pre-training for full stack speech processing. arXiv preprint arXiv:2110.13900, 2021.

[6] Rendi Chevi, Radityo Eko Prasojo, Alham Fikri Aji, Andros Tjandra, and Sakriani Sakti. Nix-TTS: Lightweight and end-to-end text-to-speech via module-wise distillation. In Proc. IEEE Spoken Language Technology Workshop (SLT), 2022. arXiv:2203.15643.

[7] Alexandre Défossez, Jade Copet, Gabriel Synnaeve, and Yossi Adi. High fidelity neural audio compression. arXiv preprint arXiv:2210.13438, 2022.

[8] Hui-Peng Du, Ye-Xin Lu, Yang Ai, and Zhen-Hua Ling. APNet2: High-quality and higheficiency neural vocoder with direct prediction of amplitude and phase spectra. arXiv preprint arXiv:2311.11545, 2023.

[9] Hui-Peng Du, Yang Ai, and Zhen-Hua Ling. A distilled low-latency neural vocoder with explicit amplitude and phase prediction. In Proc. APSIPA ASC, 2025. arXiv:2509.13667.

[10] Michael Hansen and The Rhasspy Project. Piper: A fast, local neural text to speech system. https://github.com/rhasspy/piper, 2023.

[11] hexgrad. Kokoro-82M. https://huggingface.co/hexgrad/Kokoro-82M, 2025. Hugging Face model card, v1.0.

[12] Geofrey Hinton, Oriol Vinyals, and Jef Dean. Distilling the knowledge in a neural network. arXiv preprint arXiv:1503.02531, 2015.

[13] Wen-Chin Huang and Tomoki Toda. Attacking UTMOS: Probing the robustness of a speech quality assessment model. In Proc. IEEE Spoken Language Technology Workshop (SLT), 2026. arXiv:2606.31105.

[14] Xun Huang and Serge Belongie. Arbitrary style transfer in real-time with adaptive instance normalization. In Proc. IEEE International Conference on Computer Vision (ICCV), 2017. arXiv:1703.06868.

[15] Won Jang, Dan Lim, Jaesam Yoon, Bongwan Kim, and Juntae Kim. UnivNet: A neural vocoder with multi-resolution spectrogram discriminators for high-fidelity waveform generation. In Proc. Interspeech, 2021. arXiv:2106.07889.

[16] Takuhiro Kaneko, Kou Tanaka, Hirokazu Kameoka, and Shogo Seki. iSTFTNet: Fast and lightweight mel-spectrogram vocoder incorporating inverse short-time Fourier transform. In Proc. IEEE ICASSP, 2022. arXiv:2203.02395.

[17] Takuhiro Kaneko, Hirokazu Kameoka, Kou Tanaka, and Shogo Seki. iSTFTNet2: Faster and more lightweight iSTFT-based neural vocoder using 1D-2D CNN. In Proc. Interspeech, 2023. arXiv:2308.07117.

[18] Masaya Kawamura, Yuma Shirahata, Ryuichi Yamamoto, and Kentaro Tachibana. Lightweight and high-fidelity end-to-end text-to-speech with multi-band generation and inverse short-time Fourier transform. In Proc. IEEE ICASSP, 2023. arXiv:2210.15975.

[19] Hyeongju Kim, Jinhyeok Yang, Yechan Yu, Seunghun Ji, Jacob Morton, Frederik Bous, Joon Byun, and Juheon Lee. SupertonicTTS: Towards highly eficient and streamlined text-to-speech system. arXiv preprint arXiv:2503.23108, 2025.

[20] Jaehyeon Kim, Jungil Kong, and Juhee Son. Conditional variational autoencoder with adversarial learning for end-to-end text-to-speech. In International Conference on Machine Learning (ICML), 2021. arXiv:2106.06103.

[21] KittenML. KittenTTS. https://github.com/KittenML/KittenTTS, 2025.

[22] Jungil Kong, Jaehyeon Kim, and Jaekyoung Bae. HiFi-GAN: Generative adversarial networks for eficient and high fidelity speech synthesis. In Advances in Neural Information Processing Systems (NeurIPS), 2020. arXiv:2010.05646.

[23] Rithesh Kumar, Prem Seetharaman, Alejandro Luebs, Ishaan Kumar, and Kundan Kumar. High-fidelity audio compression with improved RVQGAN. In Advances in Neural Information Processing Systems (NeurIPS), 2023. arXiv:2306.06546.

[24] Cheng-I Jef Lai, Erica Cooper, Yang Zhang, Shiyu Chang, Kaizhi Qian, Yi-Lun Liao, Yung Sung Chuang, Alexander H. Liu, Junichi Yamagishi, David Cox, and James Glass. On the interplay between sparsity, naturalness, intelligibility, and prosody in speech synthesis. arXiv preprint arXiv:2110.01147, 2021.

[25] Zhenzhong Lan, Mingda Chen, Sebastian Goodman, Kevin Gimpel, Piyush Sharma, and Radu Soricut. ALBERT: A lite BERT for self-supervised learning of language representations. In International Conference on Learning Representations (ICLR), 2020. arXiv:1909.11942.

[26] Jean Laroche and Mark Dolson. Improved phase vocoder time-scale modification of audio. IEEE Transactions on Speech and Audio Processing, 7(3):323–332, 1999. doi: 10.1109/89.759041.

[27] Sang-gil Lee, Wei Ping, Boris Ginsburg, Bryan Catanzaro, and Sungroh Yoon. BigVGAN: A universal neural vocoder with large-scale training. In International Conference on Learning Representations (ICLR), 2023. arXiv:2206.04658.

[28] Yinghao Aaron Li, Cong Han, and Nima Mesgarani. Styletts: A style-based generative model for natural and diverse text-to-speech synthesis. arXiv preprint arXiv:2205.15439, 2022.

[29] Yinghao Aaron Li, Cong Han, Xilin Jiang, and Nima Mesgarani. HiFTNet: A fast high-quality neural vocoder with harmonic-plus-noise filter and inverse short time Fourier transform. arXiv preprint arXiv:2309.09493, 2023.

[30] Yinghao Aaron Li, Cong Han, Xilin Jiang, and Nima Mesgarani. Phoneme-level BERT for enhanced prosody of text-to-speech with grapheme predictions. arXiv preprint arXiv:2301.08810, 2023.

[31] Yinghao Aaron Li, Cong Han, Vinay S. Raghavan, Gavin Mischler, and Nima Mesgarani. Styletts 2: Towards human-level text-to-speech through style difusion and adversarial training with large speech language models. In Advances in Neural Information Processing Systems (NeurIPS), 2023. arXiv:2306.07691.

[32] Yinghao Aaron Li, Xilin Jiang, Cong Han, and Nima Mesgarani. StyleTTS-ZS: Eficient high-quality zero-shot text-to-speech synthesis with distilled time-varying style difusion. arXiv preprint arXiv:2409.10058, 2024.

[33] Renqian Luo, Xu Tan, Rui Wang, Tao Qin, Jinzhu Li, Sheng Zhao, Enhong Chen, and Tie-Yan Liu. LightSpeech: Lightweight and fast text to speech with neural architecture search. In Proc. IEEE ICASSP, 2021. arXiv:2102.04040.

[34] Yuanjun Lv, Hai Li, Ying Yan, Junhui Liu, Danming Xie, and Lei Xie. FreeV: Free lunch for vocoders through pseudo inversed mel filter. In Proc. Interspeech, 2024. arXiv:2406.08196.

[35] Stephen Merity, Caiming Xiong, James Bradbury, and Richard Socher. Pointer sentinel mixture models. In International Conference on Learning Representations (ICLR), 2017. arXiv:1609.07843.

[36] oddadmix. Kokoro-7M-Distill. https://huggingface.co/oddadmix/Kokoro-7M-Distill, 2026. Hugging Face model card and training notes.

[37] Takuma Okamoto, Haruki Yamashita, Yamato Ohtani, Tomoki Toda, and Hisashi Kawai. WaveNeXt: ConvNeXt-based fast neural vocoder without ISTFT layer. In Proc. IEEE

Automatic Speech Recognition and Understanding Workshop (ASRU), 2023. doi: 10.1109/AS RU57964.2023.10389765.

[38] ONNX Community. Kokoro-82M-v1.0-ONNX. https://huggingface.co/onnx-community/Kok oro-82M-v1.0-ONNX, 2025.

[39] Kuldip Paliwal, Kamil Wójcicki, and Benjamin Shannon. The importance of phase in speech enhancement. Speech Communication, 53(4):465–494, 2011. doi: 10.1016/j.specom.2010.12.003.

[40] Kunat Pipatanakul, Potsawee Manakul, Warit Sirichotedumrong, Sittipong Sripaisarnmongkol, Pakorn Nathong, and Phatrasek Jirabovonvisut. Building and evaluating fixed-voice Thai TTS from synthetic speech. arXiv preprint arXiv:2609.03502, 2026.

[41] Yi Ren, Yangjun Ruan, Xu Tan, Tao Qin, Sheng Zhao, Zhou Zhao, and Tie-Yan Liu. FastSpeech: Fast, robust and controllable text to speech. In Advances in Neural Information Processing Systems (NeurIPS), 2019. arXiv:1905.09263.

[42] Yi Ren, Chenxu Hu, Xu Tan, Tao Qin, Sheng Zhao, Zhou Zhao, and Tie-Yan Liu. FastSpeech 2: Fast and high-quality end-to-end text to speech. In International Conference on Learning Representations (ICLR), 2021. arXiv:2006.04558.

[43] Resemble AI. Resemblyzer. https://github.com/resemble-ai/Resemblyzer, 2019. Version 0.1.4.

[44] Takaaki Saeki, Detai Xin, Wataru Nakata, Tomoki Koriyama, Shinnosuke Takamichi, and Hiroshi Saruwatari. UTMOS: UTokyo-SaruLab system for VoiceMOS challenge 2022. In Proc. Interspeech, 2022. arXiv:2204.02152.

[45] Hubert Siuzdak. Vocos: Closing the gap between time-domain and Fourier-based neural vocoders for high-quality audio synthesis. arXiv preprint arXiv:2306.00814, 2023.

[46] Ashish Thapa. sanoTTS: The smallest real-time neural TTS on a general-purpose microcontroller. arXiv preprint arXiv:2608.21378, 2026.

[47] Aaron van den Oord, Yazhe Li, Igor Babuschkin, Karen Simonyan, Oriol Vinyals, Koray Kavukcuoglu, et al. Parallel WaveNet: Fast high-fidelity speech synthesis. arXiv preprint arXiv:1711.10433, 2017.

[48] Xin Wang and Junichi Yamagishi. Neural harmonic-plus-noise waveform model with trainable maximum voice frequency for text-to-speech synthesis. In Proc. ISCA Speech Synthesis Workshop (SSW), 2019. arXiv:1908.10256.

[49] Xin Wang, Shinji Takaki, and Junichi Yamagishi. Neural source-filter-based waveform model for statistical parametric speech synthesis. arXiv preprint arXiv:1810.11946, 2018.

[50] Ryuichi Yamamoto, Eunwoo Song, and Jae-Min Kim. Parallel WaveGAN: A fast waveform generation model based on generative adversarial networks with multi-resolution spectrogram. In Proc. IEEE ICASSP, 2020. arXiv:1910.11480.

[51] Reo Yoneyama, Atsushi Miyashita, Ryuichi Yamamoto, and Tomoki Toda. Wavehax: Aliasingfree neural waveform synthesis based on 2D convolution and harmonic prior for reliable complex spectrogram estimation. IEEE/ACM Transactions on Audio, Speech, and Language Processing (accepted), 2024. arXiv:2411.06807.

## Appendix

## A DTW log-mel distance

The distance is the mean absolute diference between RMS-normalized log-mel spectrograms after dynamic-time-warping alignment, so a rendition that is slightly faster or slower is not penalized for timing alone. It is not gain-invariant without RMS normalization. The ONNX export of the teacher is 1.44× louder than the PyTorch package, which at first showed up as a 0.69 gap. Table 6 gives reference points on the same 5 sentences. Two renditions at 0.39 could not be told apart by ear, and one at 0.94 sounded close to the teacher but slightly odd in places, so audible diferences begin somewhere between about 0.4 and 0.9.

<table><tr><td>Reference point</td><td>DTW log-mel</td><td>Duration change</td></tr><tr><td>Teacher against itself, second run (random excitation)</td><td>0.09</td><td>0</td></tr><tr><td>All weights fp16</td><td>0.11</td><td>0</td></tr><tr><td>ONNX fp32 export against PyTorch</td><td>0.21</td><td>0</td></tr><tr><td>All weights int8 per channel, activations fp32</td><td>0.28</td><td>25 ms</td></tr><tr><td>Teacher at speed 0.97 (timing change only)</td><td>0.36</td><td>130 ms</td></tr><tr><td>Teacher on CPU against Apple MPS</td><td>0.39</td><td>0</td></tr><tr><td>Prebuilt dynamic-int8 ONNX (activations quantized)</td><td>0.58</td><td>65 ms</td></tr><tr><td>All weights int4 group-64</td><td>0.67</td><td>60 ms</td></tr><tr><td>A different voice (af_bella), same text</td><td>1.27</td><td>445 ms</td></tr></table>

Table 6: Reference points for the distance metric.

## B Quantization sensitivity of the teacher

We quantized the weights of one part of Kokoro at a time, keeping activations in fp32, and measured the change in the output with the distance of Appendix A (Table 7). Sensitivity runs opposite to size. The decoder’s convolutional blocks, 41% of the parameters, are unchanged at 8 bits and change little at 4 bits. The text side changes more at 8 bits, because a nudged duration moves every later frame. Quantizing all weights to 8 bits shifts durations by 25 ms on average. The prebuilt dynamic-int8 ONNX file, which also quantizes activations, shifts them by 65 ms and doubles the distance. All weights in fp16 are indistinguishable from fp32.

## C Decoder sizes

<table><tr><td>Part</td><td>Params</td><td>8-bit</td><td>4-bit (groups)</td><td>4-bit</td><td>Timing shift, 8-bit</td></tr><tr><td>ALBERT</td><td>6.3M</td><td>0.263</td><td>0.495</td><td>0.555</td><td>10 ms</td></tr><tr><td>Text encoder</td><td>5.6M</td><td>0.153</td><td>0.266</td><td>0.319</td><td>5 ms</td></tr><tr><td>Prosody predictor</td><td>16.2M</td><td>0.312</td><td>0.379</td><td>0.402</td><td>25 ms</td></tr><tr><td>Decoder AdaIN</td><td>33.6M</td><td>0.090</td><td>0.126</td><td>0.179</td><td>0</td></tr><tr><td>Generator</td><td>19.7M</td><td>0.103</td><td>0.354</td><td>0.537</td><td>0</td></tr><tr><td>All weights</td><td>81.8M</td><td>0.270</td><td>0.624</td><td></td><td>25 ms</td></tr></table>

Table 7: Quantizing the weights of one part of Kokoro at a time, with the rest at full precision (8-bit per channel, 4-bit in groups of 64, 4-bit per channel). Each value is the DTW log-mel distance from the full-precision teacher on 5 sentences. Lower is better, and 0.09, the teacher’s diference from its own second run, means no real change. The 0.4M projection after ALBERT is not quantized on its own. Snake activation parameters are kept in fp32, because quantizing them rounds small values to zero and produces NaNs.

<table><tr><td>Preset</td><td>Widths and kernels</td><td>Params</td><td>Generator</td><td>GFLOP/s audio</td></tr><tr><td>Teacher</td><td>1024 / 512 / 3,7,11</td><td>53.3M</td><td>19.7M</td><td>51.9</td></tr><tr><td>A (Paradee)</td><td>256 / 128 / 3,7,11</td><td>3.85M</td><td>1.19M</td><td>3.36</td></tr><tr><td>B</td><td>256 / 128 / 3,7</td><td>3.49M</td><td>0.83M</td><td>2.28</td></tr><tr><td>C</td><td>192 / 96 / 3,7</td><td>2.16M</td><td>0.48M</td><td>1.31</td></tr><tr><td>D</td><td>128 / 64 / 3,7</td><td>1.15M</td><td>0.23M</td><td>0.61</td></tr><tr><td>W2 (wider final stage)</td><td>128 / 256 / 3,7</td><td>4.39M</td><td>3.12M</td><td>8.2</td></tr><tr><td>L</td><td>384 / 192 / 3,7,11</td><td>7.86M</td><td>2.58M</td><td>7.44</td></tr></table>

Table 8: Student decoders, each a copy of Kokoro’s decoder with scaled widths.