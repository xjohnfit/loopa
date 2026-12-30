import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';
import type { RootState } from '../app/store';
import { Alert } from 'react-native';

const BASE_URL = 'https://api.loopa.codewithxjohn.com/api';

export interface Category {
    id: string;
    name: string;
    color: string;
}

export type Recurrence = 'recurring' | 'once';

export interface Task {
    id: string;
    title: string;
    time: string;
    category_id: string;
    category_name: string;
    category_color: string;
    recurrence: Recurrence;
    scheduled_date: string | null;
}

export interface DayTask extends Task {
    completed: boolean;
}

export interface AuthResponse {
    token: string;
}

export const apiSlice = createApi({
    reducerPath: 'api',
    baseQuery: fetchBaseQuery({
        baseUrl: BASE_URL,
        prepareHeaders: (headers, { getState }) => {
            const token = (getState() as RootState).auth.token;
            if (token) headers.set('Authorization', `Bearer ${token}`);
            return headers;
        },
    }),
    tagTypes: ['Tasks', 'Day', 'Categories'],
    endpoints: (builder) => ({
        register: builder.mutation<
            AuthResponse,
            { email: string; password: string }
        >({
            query: (body) => ({ url: '/auth/register', method: 'POST', body }),
        }),
        login: builder.mutation<
            AuthResponse,
            { email: string; password: string }
        >({
            query: (body) => ({ url: '/auth/login', method: 'POST', body }),
        }),
        getCategories: builder.query<Category[], void>({
            query: () => '/categories',
            providesTags: ['Categories'],
        }),
        createCategory: builder.mutation<
            Category,
            { name: string; color: string }
        >({
            query: (body) => ({ url: '/categories', method: 'POST', body }),
            invalidatesTags: ['Categories'],
        }),
        getTasks: builder.query<Task[], void>({
            query: () => '/tasks',
            providesTags: ['Tasks'],
        }),
        createTask: builder.mutation<
            Task,
            {
                title: string;
                time: string;
                category_id: string;
                recurrence: Recurrence;
                scheduled_date: string | null;
            }
        >({
            query: (body) => ({ url: '/tasks', method: 'POST', body }),
            invalidatesTags: ['Tasks', 'Day'],
        }),
        updateTask: builder.mutation<
            Task,
            {
                id: string;
                title: string;
                time: string;
                category_id: string;
                recurrence: Recurrence;
                scheduled_date: string | null;
            }
        >({
            query: ({ id, ...body }) => ({
                url: `/tasks/${id}`,
                method: 'PUT',
                body,
            }),
            invalidatesTags: ['Tasks', 'Day'],
        }),
        deleteTask: builder.mutation<void, string>({
            query: (id) => ({ url: `/tasks/${id}`, method: 'DELETE' }),
            invalidatesTags: ['Tasks', 'Day'],
        }),
        deleteAccount: builder.mutation<void, void>({
            query: () => ({ url: '/auth/me', method: 'DELETE' }),
        }),

        getDay: builder.query<DayTask[], string>({
            query: (date) => `/days/${date}`,
            providesTags: ['Day'],
        }),
        toggleTaskCompletion: builder.mutation<
            DayTask,
            { date: string; taskId: string; completed: boolean }
        >({
            query: ({ date, taskId, completed }) => ({
                url: `/days/${date}/tasks/${taskId}`,
                method: 'PATCH',
                body: { completed },
            }),
            async onQueryStarted(
                { date, taskId, completed },
                { dispatch, queryFulfilled },
            ) {
                const patchResult = dispatch(
                    apiSlice.util.updateQueryData('getDay', date, (draft) => {
                        const task = draft.find((t) => t.id === taskId);
                        if (task) task.completed = completed;
                    }),
                );
                try {
                    await queryFulfilled;
                } catch {
                    patchResult.undo();
                    Alert.alert(
                        'Something went wrong',
                        'Could not update the task. Please try again.',
                    );
                }
            },
        }),
    }),
});

export const {
    useRegisterMutation,
    useLoginMutation,
    useGetCategoriesQuery,
    useCreateCategoryMutation,
    useGetTasksQuery,
    useCreateTaskMutation,
    useUpdateTaskMutation,
    useDeleteTaskMutation,
    useDeleteAccountMutation,
    useGetDayQuery,
    useToggleTaskCompletionMutation,
} = apiSlice;
